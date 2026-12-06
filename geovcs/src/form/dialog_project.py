import os

from qgis.PyQt import uic
from qgis.PyQt.QtCore import QRegularExpression
from qgis.PyQt.QtGui import QRegularExpressionValidator
from qgis.PyQt.QtWidgets import QDialog, QMessageBox

from geovcs.src.constant import FORM_DIRECTORY_PATH

FORM_FILE = os.path.join(FORM_DIRECTORY_PATH, "dialog_project.ui")

FORM_CLASS, _ = uic.loadUiType(FORM_FILE)

PROJECT_NAME_MAX_LENGTH = 255
PROJECT_NAME_PATTERN = QRegularExpression(r"^[^./\\]{1,255}$")


class GeoVCSDialogProject(QDialog, FORM_CLASS):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)

        self.edit_project_name.setMaxLength(PROJECT_NAME_MAX_LENGTH)
        self.edit_project_name.setValidator(
            QRegularExpressionValidator(PROJECT_NAME_PATTERN, self)
        )

    def accept(self):
        if not self._validate():
            return
        super().accept()

    def _validate(self) -> bool:
        project_name = self.edit_project_name.text().strip()

        if not project_name:
            QMessageBox.warning(
                self,
                f"{self.windowTitle()} - Validation Error",
                "A project name is required.",
            )
            self.edit_project_name.setFocus()
            return False

        if len(project_name) > PROJECT_NAME_MAX_LENGTH:
            QMessageBox.warning(
                self,
                f"{self.windowTitle()} - Validation Error",
                f"The project name must not exceed {PROJECT_NAME_MAX_LENGTH} characters.",
            )
            self.edit_project_name.setFocus()
            return False

        if not PROJECT_NAME_PATTERN.match(project_name).hasMatch():
            QMessageBox.warning(
                self,
                f"{self.windowTitle()} - Validation Error",
                "The project name must not contain dots (.), forward slashes (/) "
                "or backslashes (\\).",
            )
            self.edit_project_name.setFocus()
            return False

        return True

    @classmethod
    def execute(cls, initial_name: str = "", parent=None) -> tuple[str | None, bool]:
        dialog = cls(parent)
        dialog._load_data(initial_name)

        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                return dialog._get_data(), True
            return None, False
        finally:
            dialog.deleteLater()

    def _get_data(self) -> str:
        return self.edit_project_name.text().strip()

    def _load_data(self, initial_name: str):
        self.edit_project_name.setText(initial_name or "")
        self.edit_project_name.selectAll()


class GeoVCSDialogSaveProject(GeoVCSDialogProject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GeoVCS - Save Project")


class GeoVCSDialogRenameProject(GeoVCSDialogProject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GeoVCS - Rename Project")
