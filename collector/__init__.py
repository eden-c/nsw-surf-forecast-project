"""Collects Surfline ratings on your own laptop, for training a classifier later.

Surfline's terms are reported to ban automated access, so read them before you use the
`collect` command. Saving pages by hand and using `import` needs no automation.

    python -m collector login      open the browser so you can log in to Surfline yourself
    python -m collector collect    open each spot's page, one at a time, and save it
    python -m collector import     read pages you saved by hand
    python -m collector reread     read every saved page again, after fixing the reader
"""
