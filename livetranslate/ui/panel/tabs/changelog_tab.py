"""Changelog tab: renders the latest i18n changelog as HTML."""

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QTextBrowser, QVBoxLayout

from livetranslate.ui.dialogs import _load_latest_changelog
from livetranslate.ui.panel._tab_base import TabBase


class ChangelogTab(TabBase):
    def __init__(self, panel):
        super().__init__(panel)
        layout = QVBoxLayout(self)
        _, html = _load_latest_changelog()
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(html)
        browser.setFont(QFont("Microsoft YaHei UI", 10))
        layout.addWidget(browser)
