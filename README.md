# Altered Proxy Browser

Use this folder to build Altered TCG proxy print files for MPC Autofill.

## Table of Contents

- [Start the App](#start-the-app)
- [Folder Guide](#folder-guide)
- [Using the Browser](#using-the-browser)
  - [Browse Tab](#browse-tab)
  - [Creating an Order](#creating-an-order)
  - [Adding Cards to an Order](#adding-cards-to-an-order)
  - [Order Tab](#order-tab)
  - [Preparing MPC Files](#preparing-mpc-files)
  - [Running MPC Autofill](#running-mpc-autofill)
- [Custom Card Back](#custom-card-back)
- [Troubleshooting](#troubleshooting)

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

## Folder Guide

- `Start.command`: macOS launcher.
- `Start-Windows.bat`: Windows launcher.
- `output/`: generated files for MPC workflows.
- `app/`: app files and downloaded dependencies. You normally do not need to open
  this folder.

## Using the Browser

The app has two tabs at the top of the page: **Browse** and **Order**. Use Browse
to find cards and add them to an order, then switch to Order to prepare files and
submit them to MPC Autofill.

### Browse Tab

The Browse tab shows a paginated grid of every card in the database. Use the
filters at the top to narrow results:

- **Language** -- choose English, French, Spanish, Italian, or German.
- **Set** -- filter by card set.
- **Faction** -- filter by faction.
- **Search** -- type a card name to search (results update as you type).

Page through results with the Previous / Next buttons at the bottom.

### Creating an Order

Before you can add cards you need an order to put them in.

1. Click **+ New Order** in the header bar.
2. Type a name for the order and press **Create** (or Enter).
3. The new order is now selected in the dropdown.

You can switch between orders at any time using the dropdown. To remove an order,
select it and click **Delete**.

### Adding Cards to an Order

With an order selected, every card tile gains +/- controls on hover:

- Click **+** to add a copy of that card to the current order.
- Click **-** to remove a copy. A badge on the card shows the current quantity.

To add 1 copy of every card that matches your current filters at once, click **Add all**.

### Order Tab

Click the **Order** tab to see the cards in your current order. The tab label
shows the total card count. At the top of the order view you will see:

- A summary line with the number of unique cards and total copies.
- Three workflow buttons: **Prepare MPC Files**, **Open Output Folder**, and
  **Run MPC Autofill**.
- A status line that shows progress or error messages from each action.

Below the workflow panel the order's cards are listed with the same +/- controls
so you can adjust quantities without switching back to Browse.

### Preparing MPC Files

Click **Prepare MPC Files** to generate the print-ready images, CSV, and XML that
MPC Autofill needs. This step:

1. Adds bleed to each card image and saves it to the `output/print/` folder.
2. Exports a CSV listing every card in the order.
3. Writes a `cards.xml` file that the MPC Autofill desktop tool reads.

The status line confirms which files were created. You can click **Open Output
Folder** to inspect them.

### Running MPC Autofill

After preparing files, click **Run MPC Autofill** to launch the MPC Autofill
desktop tool. It opens in a separate window, reads the `cards.xml` from the
output folder, and automates the card upload process on the Make Playing Cards
website.

**End-to-end summary:**

1. Create an order and add the cards you want.
2. Switch to the Order tab.
3. Click **Prepare MPC Files** and wait for the status confirmation.
4. Click **Run MPC Autofill** to start the upload.

## Custom Card Back

By default the app generates a blank white card-back image the first time you
prepare MPC files. To use your own design, replace the file at:

```
output/print/cardbacks/white-cardback.png
```

The image should be **1644 x 2244 pixels** at **600 DPI** (PNG format). Drop your
file in before clicking **Prepare MPC Files** -- the app will use the existing
image instead of generating a new one.

## Troubleshooting

If the browser does not open automatically, go to `http://127.0.0.1:1111/` in
your browser.

If startup fails on the first run, check that the computer has internet access
and try the launcher again.

If the initial card database download hangs or stalls during the "Updating files..." step,
then quit the program and re-launch the script.

If either the card database or MPC-autofill tool fails in the middle of its download, you
may need to delete that folder from `./app/vendor/` so that the launcher can re-download them.

