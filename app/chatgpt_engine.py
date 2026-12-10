from pathlib import Path
from playwright.sync_api import sync_playwright
import re
import time
import tempfile
import os
import subprocess
import json
import threading
from urllib.request import build_opener, ProxyHandler
from urllib.parse import urlparse


_chrome_lock = threading.Lock()


def app_data_dir():
    root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "ImageBatchStudio"
    root.mkdir(parents=True, exist_ok=True)
    return root


def find_chrome():
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe", 0, winreg.KEY_READ | view) as key:
                    candidate = Path(winreg.QueryValueEx(key, "")[0].strip('"'))
                    if candidate.is_file():
                        return candidate
            except OSError:
                pass
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return next((p for p in (Path(r) / "Google/Chrome/Application/chrome.exe" for r in roots if r) if p.is_file()), None)


def chrome_ready(port=9223):
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/json/version", timeout=0.5) as response:
            data = json.load(response)
        return bool(data.get("webSocketDebuggerUrl")) and "Chrome/" in data.get("Browser", "")
    except (OSError, ValueError):
        return False


def ensure_chrome(port=9223):
    with _chrome_lock:
        if chrome_ready(port):
            return
        chrome = find_chrome()
        if chrome is None:
            raise RuntimeError("Google Chrome introuvable. Verifie son installation.")
        profile = app_data_dir() / "chrome_profile"
        profile.mkdir(parents=True, exist_ok=True)
        subprocess.Popen([str(chrome), f"--remote-debugging-port={port}",
                          f"--user-data-dir={profile}", "--no-first-run",
                          "--no-default-browser-check", "https://chatgpt.com/"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if chrome_ready(port):
                return
            time.sleep(0.5)
        raise RuntimeError("Chrome ne repond pas sur le port 9223. Ferme le Chrome dedie puis reessaie.")


class ChatGPTAutomation:
    def __init__(self, port=9223):
        self.port = port
        self.playwright = None
        self.browser = None
        self.page = None
        self.generated_files = {}

    def connect(self):
        ensure_chrome(self.port)
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.connect_over_cdp(
            f"http://127.0.0.1:{self.port}"
        )

        pages = []
        for context in self.browser.contexts:
            pages.extend(context.pages)

        chatgpt_pages = [
            page for page in pages
            if urlparse(page.url).hostname == "chatgpt.com"
        ]

        if not chatgpt_pages:
            if not self.browser.contexts:
                raise RuntimeError("Aucun profil Chrome disponible.")
            page = self.browser.contexts[0].new_page()
            page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=30000)
            chatgpt_pages.append(page)

        self.page = chatgpt_pages[-1]
        self.page.bring_to_front()
        self.page.wait_for_load_state(
            "domcontentloaded", timeout=15000
        )

        return {
            "url": self.page.url,
            "title": self.page.title()
        }

    def disconnect(self):
        if self.playwright:
            self.playwright.stop()
            self.playwright = None

    def resolve_references(self, task):
        paths = []

        for ref in task.get("references", []):
            if ref["type"] == "file":
                path = Path(ref["path"]).resolve()

            elif ref["type"] == "generated":
                number = ref["number"]

                if number not in self.generated_files:
                    raise RuntimeError(
                        f"Image du PROMPT {number:03d} introuvable."
                    )

                path = self.generated_files[number]

            else:
                raise RuntimeError("Type de référence inconnu.")

            if not path.is_file():
                raise FileNotFoundError(
                    f"Image de référence introuvable: {path}"
                )

            paths.append(path)

        return paths

    def attach_references(self, paths):
        if not paths:
            return

        inputs = self.page.locator('input[type="file"]')

        for index, file_path in enumerate(paths, start=1):
            image_input = None

            for i in range(inputs.count()):
                candidate = inputs.nth(i)
                accept = candidate.get_attribute("accept", timeout=5000)

                if accept and "image/*" in accept and "video/*" not in accept:
                    image_input = candidate
                    break

            if image_input is None:
                raise RuntimeError(
                    "Champ de téléchargement des images introuvable."
                )

            image_input.set_input_files(
                str(file_path),
                timeout=20000
            )

            self.page.wait_for_timeout(1500)
            self.close_storage_warning()

            print(
                f"Référence {index}/{len(paths)} ajoutée : "
                f"{Path(file_path).name}"
            )

        print(f"{len(paths)} référence(s) ajoutée(s) au total.")


    def close_storage_warning(self):
        page = self.page

        heading = page.get_by_text(
            "Fichier ajouté au chat uniquement",
            exact=True
        )

        try:
            heading.wait_for(state="visible", timeout=5000)
        except Exception:
            return False

        dialog = page.get_by_role("dialog")
        dialog.wait_for(state="visible", timeout=5000)

        # Select the actual X button, never the storage-management button.
        close_button = dialog.get_by_role(
            "button",
            name="Fermer la boîte de dialogue",
            exact=True
        )

        if close_button.count() != 1:
            raise RuntimeError(
                "Bouton X introuvable ou non unique. "
                "Aucune action effectuée."
            )

        close_button.click(timeout=5000)
        dialog.wait_for(state="hidden", timeout=10000)

        page.wait_for_timeout(500)
        print("Fenêtre de stockage fermée avec le bouton X.")
        return True

    def wait_for_new_image(self, previous_sources, timeout=300):
        """
        Attend la fin de génération, puis retourne la première image nouvelle.
        Ne dépend pas de la présence du bouton Envoyer : selon la version de
        l'interface ChatGPT, son libellé/état peut varier.
        """
        page = self.page
        images = page.locator(
            'button[data-testid="generated-image-preview"]'
        )
        composer = self.active_composer()

        stop_selectors = [
            'button[data-testid="stop-button"]',
            'button[aria-label*="Arrêter la génération"]',
            'button[aria-label*="Stop generating"]',
            'button[aria-label*="Stop"]',
        ]

        deadline = time.monotonic() + timeout
        first_seen_at = None
        last_new_sources = None
        last_log_at = 0

        while time.monotonic() < deadline:
            current_sources = images.evaluate_all(
                "(buttons) => buttons.map(button => "
                "button.querySelector('img')?.getAttribute('src')).filter(Boolean)"
            )
            new_sources = [
                src for src in current_sources if src not in previous_sources
            ]

            if new_sources:
                if new_sources != last_new_sources:
                    last_new_sources = list(new_sources)
                    first_seen_at = time.monotonic()
                    print(
                        f"{len(new_sources)} nouvelle(s) image(s) détectée(s); "
                        "attente de la fin de génération..."
                    )

                generation_running = False
                for selector in stop_selectors:
                    try:
                        locator = page.locator(selector)
                        for i in range(locator.count()):
                            if locator.nth(i).is_visible():
                                generation_running = True
                                break
                    except Exception:
                        continue
                    if generation_running:
                        break

                try:
                    composer_ready = (
                        composer.count() > 0
                        and composer.is_visible()
                        and composer.get_attribute("contenteditable") == "true"
                    )
                except Exception:
                    composer_ready = False

                stable_long_enough = (
                    first_seen_at is not None
                    and time.monotonic() - first_seen_at >= 5
                )

                if stable_long_enough and not generation_running and composer_ready:
                    # Re-read DOM and select the first newly generated preview.
                    final_sources = images.evaluate_all(
                        "(buttons) => buttons.map(button => "
                        "button.querySelector('img')?.getAttribute('src'))"
                    )
                    first_new_index = next(
                        (
                            i for i, src in enumerate(final_sources)
                            if src and src not in previous_sources
                        ),
                        None
                    )
                    if first_new_index is not None:
                        count_new = sum(
                            1 for src in final_sources if src and src not in previous_sources
                        )
                        print(
                            f"Génération terminée : {count_new} image(s) détectée(s). "
                            "Téléchargement de la première uniquement."
                        )
                        return images.nth(first_new_index)

            now = time.monotonic()
            if now - last_log_at >= 15:
                print("Attente de la fin de génération ChatGPT...")
                last_log_at = now

            time.sleep(1)

        raise TimeoutError(
            "La génération a produit une image mais l'interface n'a pas confirmé "
            "la fin dans le délai imparti. Vérifiez que le bouton Stop a disparu "
            "et que le champ de saisie est de nouveau disponible."
        )


    def active_composer(self):
        selector = '[contenteditable="true"][aria-label="Demander \u00e0 ChatGPT"]:visible'
        candidates = self.page.locator(selector)

        focused = self.page.locator(selector + ":focus")

        if focused.count() == 1:
            return focused

        if candidates.count() == 1:
            return candidates

        if candidates.count() > 1:
            raise RuntimeError(
                "Plusieurs champs actifs. Ferme les fenetres secondaires de ChatGPT."
            )

        return candidates

    def ensure_conversation(self):
        page = self.page
        composer = self.active_composer()
        for _ in range(3):
            if composer.is_visible():
                return composer
            page.keyboard.press("Escape")
            page.wait_for_timeout(700)
        editor = page.locator('[contenteditable="true"][aria-label="Décrivez les modifications"]')
        if editor.is_visible():
            # Reload the same conversation, not a new chat.
            page.reload(wait_until="domcontentloaded", timeout=30000)
        composer.wait_for(state="visible", timeout=20000)
        return composer

    def download_image(self, image_button, destination):
        page = self.page
        image_button.click(timeout=15000)
        download_button = page.get_by_role("button", name="Télécharger", exact=True)
        download_button.wait_for(state="visible", timeout=15000)
        single = page.get_by_text(re.compile(r"^Télécharger l[’']image$"))
        with page.expect_download(timeout=60000) as info:
            download_button.click(timeout=15000)
            # Single-image downloads start immediately; series open a menu.
            try:
                single.first.wait_for(state="visible", timeout=3000)
            except Exception as exc:
                from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
                if not isinstance(exc, PlaywrightTimeoutError):
                    raise
            else:
                single.first.click(timeout=10000)
        download = info.value
        download.save_as(str(destination))
        if not destination.is_file() or destination.stat().st_size == 0:
            raise RuntimeError("Le fichier téléchargé est absent ou vide.")
        self.ensure_conversation()
        return destination

    def run_task(self, task, output_dir, overwrite=False):
        number = task["number"]
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        output_name = task.get("output_name") or f"scene_{number:03d}.png"
        destination = output_dir / output_name

        if destination.exists() and not overwrite:
            raise FileExistsError(
                f"Le fichier existe déjà: {destination}"
            )

        print(f"\n===== PROMPT {number:03d} =====")

        references = self.resolve_references(task)

        # Fermer une éventuelle fenêtre d'image précédente.
        self.ensure_conversation()

        self.attach_references(references)
        self.close_storage_warning()

        image_buttons = self.page.locator(
            'button[data-testid="generated-image-preview"]'
        )
        previous_sources = set(image_buttons.evaluate_all(
            "(buttons) => buttons.map(button => "
            "button.querySelector('img')?.getAttribute('src')).filter(Boolean)"
        ))

        composer = self.active_composer()
        composer.wait_for(state="visible", timeout=15000)
        composer.fill(task["prompt"])

        send_button = self.page.get_by_role(
            "button", name="Envoyer", exact=True
        )
        send_button.click(timeout=15000)

        print("Prompt envoyé. Attente de la génération...")

        new_image = self.wait_for_new_image(previous_sources)

        print("Image générée. Téléchargement...")

        # Stage the new image on the same filesystem before replacing anything.
        with tempfile.TemporaryDirectory(prefix=".ibs-", dir=destination.parent) as temp:
            staged = Path(temp) / destination.name
            self.download_image(new_image, staged)
            from PIL import Image
            with Image.open(staged) as image:
                image.verify()
            if overwrite:
                os.replace(staged, destination)
            else:
                # Hard link fails if another file already occupies the destination.
                os.link(staged, destination)
        saved_path = destination

        self.generated_files[number] = saved_path

        print(f"TELECHARGEMENT REUSSI: {saved_path}")

        return saved_path
