# Image Batch Studio

**English | [الدارجة المغربية](README_DARIJA.md)**

Windows desktop application for automated batch image generation
through the ChatGPT web interface.

## Version 8.0.0 - Portable Edition

### Features

- Batch image generation from TXT files
- Multiple image references
- References to previously generated images
- Custom output filenames
- Multi-batch queue
- Automatic image download
- Skip existing images or overwrite
- Automatic Chrome detection and launch
- Dedicated browser profile
- Standalone Windows installer

### Requirements

- Windows 10 or 11 (64-bit)
- Google Chrome
- ChatGPT account
- Internet connection

### Development

Install dependencies:

    pip install -r requirements.txt

Run the application:

    python app/main.py

### Distribution

The Windows executable is built with PyInstaller.
The installer is built with Inno Setup.

### Privacy

Browser profiles, credentials, generated images and local data
are excluded from the Git repository.

### Roadmap

- Grok Video Studio
- Automated video generation
- Video batch queue
- Improved error recovery


