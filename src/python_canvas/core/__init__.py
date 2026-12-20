"""Parts of Python Canvas that work without any windows.

Everything in this package can be used (and tested) without creating a Qt
widget. Modules that need Qt's event loop, such as the program runner, only
use ``QtCore``.
"""
