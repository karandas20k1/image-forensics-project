"""Select an available accelerator for optional ML work."""


def select_device(torch):
    """Prefer NVIDIA CUDA, then Windows DirectML, then CPU."""
    if torch.cuda.is_available():
        return torch.device("cuda"), "CUDA GPU"

    try:
        import torch_directml

        return torch_directml.device(), "DirectML GPU"
    except (ImportError, RuntimeError):
        return torch.device("cpu"), "CPU"
