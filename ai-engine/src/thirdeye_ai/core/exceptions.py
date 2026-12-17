"""Domain exceptions for the ThirdEye AI Engine shared core."""


class AiEngineError(Exception):
    """Base exception for all ThirdEye AI Engine errors."""


class ConfigurationError(AiEngineError):
    """Raised when AI engine environment or runtime configuration is invalid."""


class ModelRegistryError(AiEngineError):
    """Base exception for model registry and loading failures."""


class ModelNotFoundError(ModelRegistryError):
    """Raised when a requested model specification or weight file is missing."""


class ModelChecksumError(ModelRegistryError):
    """Raised when a model file's SHA-256 digest does not match its manifest."""


class ModelLoadError(ModelRegistryError):
    """Raised when a model runtime fails to initialize or load a verified artifact."""


class ImageValidationError(AiEngineError):
    """Raised when an input image fails format, size, dimension, or decode checks."""


class OutputValidationError(AiEngineError):
    """Raised when structured AI output fails schema or safety validation."""
