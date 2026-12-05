import os
from collections.abc import Generator
from contextlib import contextmanager
from functools import cache
from typing import Any

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QApplication


@cache
def get_icon(file_name: str) -> QIcon:
    return QIcon(
        os.path.join(os.path.dirname(__file__), "..", "asset", "icon", file_name)
    )


@cache
def get_logo() -> QIcon:
    return QIcon(
        os.path.join(os.path.dirname(__file__), "..", "asset", "icon", "logo64.png")
    )


@contextmanager
def busy_cursor() -> Generator[None, Any, None]:
    """Show a wait cursor for the duration of a blocking operation."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def safe_text(value: Any, length: int | None = None) -> str:
    """Render an optional database value without breaking the UI."""
    text = "" if value is None else str(value)
    return text[:length] if length is not None else text


def refresh_geovcs_browser() -> None:
    """Refresh the GeoVCS root item and its layer tree in the QGIS Browser.

    The root item name includes the active branch and every layer URI contains
    the branch as well, so both must be rebuilt after a checkout.
    """
    try:
        from qgis.utils import iface

        from geovcs.src.constant import PROVIDER_KEY

        if iface is None:
            return

        model = iface.browserModel()
        if model is None:
            return

        root_path = f"/{PROVIDER_KEY}"

        # Refresh the leaf groups first. Refreshing the root can rebuild its
        # children, so doing it last prevents that rebuild from running at the
        # same time as the group database queries.
        model.refresh(f"{root_path}/projects")
        model.refresh(f"{root_path}/layers")
        model.refresh(root_path)
    except Exception:  # noqa: BLE001 - browser synchronization is best effort
        pass


def refresh_geovcs_save_action() -> None:
    """Synchronize the save action with the current project and connection.

    The action is disabled (and shows a completed icon) when the project that
    is currently loaded already lives in GeoVCS. Otherwise it is enabled as
    long as there is an active connection with a projects table.
    """
    try:
        from qgis.core import QgsApplication
        from qgis.PyQt.QtWidgets import QAction
        from qgis.utils import iface

        from geovcs.src.model import GeoVCSConnectionManager
        from geovcs.src.project_storage import is_geovcs_project_open

        if iface is None:
            return

        main_window = iface.mainWindow()
        if main_window is None:
            return

        action = main_window.findChild(QAction, "GeoVCSSaveProjectAction")
        if action is None:
            return

        default_icon = QgsApplication.getThemeIcon("/mActionSharingExport.svg")

        if is_geovcs_project_open():
            action.setIcon(QgsApplication.getThemeIcon("/mTaskComplete.svg"))
            action.setToolTip("This project is already stored in GeoVCS.")
            action.setEnabled(False)
            return

        action.setIcon(default_icon)
        action.setToolTip("Save the current project to the GeoVCS database.")

        manager = GeoVCSConnectionManager()
        enabled = False
        if manager.is_connected:
            try:
                enabled = manager.has_qgis_projects_table()
            except Exception:  # noqa: BLE001 - action state is best effort
                enabled = False

        action.setEnabled(enabled)
    except Exception:  # noqa: BLE001 - UI synchronization is best effort
        pass


def refresh_version_manager_dock() -> None:
    """Synchronize every open Version Manager dock with the current state.

    Branch lists live in more than one place (the dock combo box, the history
    dialog and the merge dialog). Whenever a branch is created or deleted
    outside the dock, the dock must be refreshed so it does not keep offering
    a branch that no longer exists on the server.
    """
    try:
        from qgis.utils import iface

        from geovcs.src.form.dock_version_manager import (
            GeoVCSDockVersionManagerDock,
        )
        from geovcs.src.model import GeoVCSConnectionManager

        if iface is None:
            return

        main_window = iface.mainWindow()
        if main_window is None:
            return

        manager = GeoVCSConnectionManager()
        for dock in main_window.findChildren(GeoVCSDockVersionManagerDock):
            if manager.is_connected:
                dock.refresh_branches()
            else:
                dock._update_connection_state()
    except Exception:  # noqa: BLE001 - UI synchronization is best effort
        pass
