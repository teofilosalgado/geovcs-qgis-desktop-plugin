from .dialog_connection import GeoVCSDialogConnectionCreate, GeoVCSDialogConnectionEdit
from .dialog_create_branch import GeoVCSDialogCreateBranch
from .dialog_history import GeoVCSDialogHistory
from .dialog_merge_branch import GeoVCSDialogMergeBranch
from .dialog_merge_conflicts import GeoVCSDialogMergeConflicts
from .dialog_save_project import GeoVCSDialogSaveProject
from .dock_version_manager import GeoVCSDockVersionManagerDock

__all__ = [
    "GeoVCSDialogConnectionCreate",
    "GeoVCSDialogConnectionEdit",
    "GeoVCSDialogCreateBranch",
    "GeoVCSDialogHistory",
    "GeoVCSDialogMergeBranch",
    "GeoVCSDialogMergeConflicts",
    "GeoVCSDialogSaveProject",
    "GeoVCSDockVersionManagerDock",
]
