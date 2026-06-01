# SFTP File Uploader

A small Windows desktop application for uploading multiple files to an SFTP
server. The interface is built with `tkinter`, and SFTP support is provided by
`paramiko`.

## Features

- Upload multiple files in one session
- Create missing remote directories automatically
- Display progress, transfer speed, and logs
- Cancel an in-progress upload
- Remember the server address, username, and remote directory locally
- Never save the SFTP password

## Requirements

- Python 3.10 or newer
- Windows, Linux, or macOS with `tkinter` available

## Run From Source

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python sftp_uploader.py
```

On Linux or macOS, activate the virtual environment with:

```bash
source .venv/bin/activate
```

The application stores non-secret connection defaults in `config.json`. This
file is ignored by Git because it may contain private server information.

## Build A Windows Executable

Install PyInstaller and use the included spec file:

```powershell
pip install pyinstaller
pyinstaller "SFTP文件上传工具.spec"
```

The executable will be generated in `dist/`.

## Security Note

The current client automatically trusts a server host key on first connection.
Verify that behavior is acceptable for your environment before using the tool
for sensitive transfers.
