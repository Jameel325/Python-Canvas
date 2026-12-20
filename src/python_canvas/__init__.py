"""Python Canvas: a simple, beautiful place to write and run Python.

The package is split into three layers:

* ``python_canvas.core``: everything that works without a window, such as
  file operations, finding the bundled Python, project environments and
  running a learner's program in a separate process.
* ``python_canvas.errors``: reading Python's error messages and explaining
  them in plain English.
* ``python_canvas.ui``: the Qt widgets that make up the window.
"""

#: The version of Python Canvas. This is the only place it is written down:
#: the package metadata, the installers and the update check all read it.
__version__ = "0.2.0"

APP_NAME = "Python Canvas"
ORGANIZATION_NAME = "Python Canvas"
#: The GitHub repository, used for links and the update check.
REPOSITORY = "Jameel325/python-canvas"
