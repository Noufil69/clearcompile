"""ClearCompile: a MiniC compiler whose error messages explain themselves."""
from .compiler import compile_source, CompileResult
from .errors import CompileError, ERROR_CODES

__version__ = "1.0.0"
__all__ = ["compile_source", "CompileResult", "CompileError", "ERROR_CODES", "__version__"]
