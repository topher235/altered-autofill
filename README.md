# Altered Proxy Browser

Use this folder to build Altered TCG proxy print files for MPC Autofill.

## Start the App

macOS:

1. Double-click `Start.command`.
2. Keep the terminal window open while using the app.

Windows:

1. Double-click `Start-Windows.bat`.
2. Keep the terminal window open while using the app.

The first launch can take several minutes. The startup script downloads the card
database, MPC Autofill, Python, and app dependencies as needed. After setup, the
browser should open automatically at `http://127.0.0.1:1111/`.

Use the order tab in the browser to prepare MPC files, open the output folder,
and start the MPC Autofill desktop tool.

## Folder Guide

- `Start.command`: macOS launcher.
- `Start-Windows.bat`: Windows launcher.
- `output/`: generated files for MPC workflows.
- `app/`: app files and downloaded dependencies. You normally do not need to open
  this folder.

## Troubleshooting

If the browser does not open automatically, go to `http://127.0.0.1:1111/` in
your browser.

If startup fails on the first run, check that the computer has internet access
and try the launcher again.
