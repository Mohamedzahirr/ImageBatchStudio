from pathlib import Path
import re


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class BatchParser:
    def __init__(self, txt_path):
        self.txt_path = Path(txt_path).resolve()
        self.tasks = []

    def resolve_file(self, value):
        value = value.strip()

        if len(value) >= 2 and value[0] == value[-1]:
            if value[0] in ('"', "'"):
                value = value[1:-1]

        path = Path(value)

        if not path.is_absolute():
            path = self.txt_path.parent / path

        return path.resolve()

    def parse_reference(self, value, prompt_number):
        value = value.strip()

        if value.upper() in ("NONE", "AUCUNE", ""):
            return None

        file_match = re.match(r"^FILE\s*:\s*(.+)$", value, re.I)

        if file_match:
            return {
                "type": "file",
                "path": self.resolve_file(file_match.group(1))
            }

        generated_match = re.match(
            r"^GENERATED\s*:\s*(\d+)$", value, re.I
        )

        if generated_match:
            target = int(generated_match.group(1))

            if target == prompt_number:
                raise ValueError(
                    f"PROMPT {prompt_number:02d}: "
                    "un prompt ne peut pas utiliser sa propre image."
                )

            return {
                "type": "generated",
                "number": target
            }

        # Compatibilité avec l'ancienne syntaxe :
        # REFERENCE: "D:\folder\image.png"
        return {
            "type": "file",
            "path": self.resolve_file(value)
        }

    def parse(self):
        content = self.txt_path.read_text(encoding="utf-8-sig")
        lines = content.splitlines()

        tasks = []
        current = None
        prompt_started = False

        def save_current():
            if current is None:
                return

            prompt = "\n".join(current["prompt_lines"]).strip()

            if not prompt:
                raise ValueError(
                    f"PROMPT {current['number']:02d} est vide."
                )

            current["prompt"] = prompt
            del current["prompt_lines"]
            tasks.append(current.copy())

        for line in lines:
            header = re.fullmatch(
                r"\s*PROMPT\s*(\d+)\s*",
                line,
                re.IGNORECASE
            )

            if header:
                save_current()

                current = {
                    "number": int(header.group(1)),
                    "references": [],
                    "prompt_lines": []
                }

                prompt_started = False
                continue

            if current is None:
                if line.strip():
                    raise ValueError(
                        "Le fichier doit commencer par PROMPT 01."
                    )
                continue

            reference_match = re.match(
                r"^\s*REFERENCE\s*:\s*(.*?)\s*$",
                line,
                re.IGNORECASE
            )

            if reference_match and not prompt_started:
                reference = self.parse_reference(
                    reference_match.group(1),
                    current["number"]
                )

                if reference is not None:
                    current["references"].append(reference)

                continue

            if line.strip():
                prompt_started = True

            if prompt_started:
                current["prompt_lines"].append(line)

        save_current()

        if not tasks:
            raise ValueError("Aucun prompt trouvé.")

        numbers = [task["number"] for task in tasks]

        if len(numbers) != len(set(numbers)):
            raise ValueError("Numéros de PROMPT dupliqués.")

        self.tasks = tasks
        self.validate()
        return self.tasks

    def validate(self):
        available_numbers = {
            task["number"] for task in self.tasks
        }

        for task in self.tasks:
            for reference in task["references"]:

                if reference["type"] == "file":
                    path = reference["path"]

                    if path.suffix.lower() not in IMAGE_EXTENSIONS:
                        raise ValueError(
                            f"PROMPT {task['number']:02d}: "
                            f"format non supporté : {path.name}"
                        )

                    if not path.is_file():
                        raise FileNotFoundError(
                            f"PROMPT {task['number']:02d}: "
                            f"image introuvable : {path}"
                        )

                elif reference["type"] == "generated":
                    target = reference["number"]

                    if target not in available_numbers:
                        raise ValueError(
                            f"PROMPT {task['number']:02d}: "
                            f"PROMPT {target:02d} n'existe pas."
                        )

                    if target >= task["number"]:
                        raise ValueError(
                            f"PROMPT {task['number']:02d}: "
                            f"GENERATED: {target:02d} doit référencer "
                            "un prompt précédent."
                        )


def parse_image_names(names_path, tasks):
    """Read optional PROMPT number -> output filename mapping."""
    names_path = Path(names_path).resolve()
    content = names_path.read_text(encoding="utf-8-sig")
    mapping = {}
    for line_no, raw in enumerate(content.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"PROMPT\s*(\d+)\s*=\s*(.+)", line, re.I)
        if not match:
            raise ValueError(
                f"Fichier Image Names, ligne {line_no}: format attendu "
                "PROMPT 01 = nom_image.png"
            )
        number = int(match.group(1))
        filename = match.group(2).strip().strip('"').strip("'")
        candidate = Path(filename)
        if candidate.name != filename or filename in (".", ".."):
            raise ValueError(
                f"Fichier Image Names, ligne {line_no}: indique uniquement un nom de fichier, sans chemin."
            )
        if candidate.suffix.lower() not in IMAGE_EXTENSIONS:
            raise ValueError(
                f"Fichier Image Names, ligne {line_no}: extension image non supportée: {filename}"
            )
        if number in mapping:
            raise ValueError(f"PROMPT {number:02d}: nom défini plusieurs fois.")
        mapping[number] = filename

    task_numbers = {task["number"] for task in tasks}
    unknown = sorted(set(mapping) - task_numbers)
    if unknown:
        raise ValueError(
            "Image Names référence des prompts inexistants: " +
            ", ".join(f"PROMPT {n:02d}" for n in unknown)
        )
    filenames = [name.casefold() for name in mapping.values()]
    if len(filenames) != len(set(filenames)):
        raise ValueError("Deux prompts utilisent le même nom de fichier.")
    return mapping


if __name__ == "__main__":
    from tkinter import Tk, filedialog

    root = Tk()
    root.withdraw()

    selected = filedialog.askopenfilename(
        title="Choisir prompts.txt",
        filetypes=[("Fichiers texte", "*.txt")]
    )

    root.destroy()

    if not selected:
        print("Aucun fichier sélectionné.")
        raise SystemExit(0)

    try:
        parser = BatchParser(selected)
        tasks = parser.parse()

        print("\n========== BATCH PREVIEW ==========\n")

        for task in tasks:
            print(f"PROMPT {task['number']:03d}")

            if not task["references"]:
                print("  Reference: NONE")

            for ref in task["references"]:
                if ref["type"] == "file":
                    print(f"  FILE: {ref['path']}")
                else:
                    print(
                        f"  GENERATED: PROMPT {ref['number']:03d}"
                    )

            print(f"  Prompt: {task['prompt'][:100]}...")
            print()

        print(f"SUCCESS: {len(tasks)} prompts validés.")

    except Exception as error:
        print(f"\nERREUR: {error}")
