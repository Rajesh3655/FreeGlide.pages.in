from PySide6.QtWidgets import QDialog, QListWidget, QVBoxLayout, QTextEdit
from PySide6.QtCore import Qt
from ..usage import history
from ..control.screen import protect
from .style import label, button


class History(QDialog):
    def __init__(self, bar):
        super().__init__(None,Qt.WindowStaysOnTopHint|Qt.Dialog)
        self.setWindowTitle("Freeglide · History")
        self.excluded = protect(self)
        self.resize(490,460)
        box = QVBoxLayout(self)
        box.addWidget(label("Recent requests","heading"))
        self.entries = history()
        self.list = QListWidget()
        self.list.addItems([item["date"]+"   "+item["request"][:65] for item in self.entries])
        box.addWidget(self.list)
        self.details = QTextEdit(readOnly=True)
        box.addWidget(self.details)
        self.list.currentRowChanged.connect(self.show_item)
        again = button("Do this again",self.accept,"primary")
        again.setEnabled(bool(self.entries))
        box.addWidget(again)
        box.addWidget(label("Review the request in the bar before pressing Enter."))
        if self.entries:
            self.list.setCurrentRow(0)
        else:
            self.details.setPlainText("No previous requests.")

    def show_item(self,index):
        item = self.entries[index]
        self.request = item["request"]
        self.details.setPlainText(self.request+"\n\n"+"\n".join(item["actions"]))
