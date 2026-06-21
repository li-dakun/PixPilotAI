"""C++ 图像引擎构建（setuptools + pybind11，免 CMake）。

主构建路径：`pip install --no-build-isolation .`（用 engine venv 的 pybind11 + 系统 clang）。
CMakeLists.txt 仅供 IDE / 未来链接 OpenCV·SIMD 等扩展使用。
"""
from pybind11.setup_helpers import Pybind11Extension, build_ext
from setuptools import setup

ext_modules = [
    Pybind11Extension(
        "pixpilot_image_engine",
        ["src/image_engine.cpp"],
        cxx_std=17,
        define_macros=[("PIXPILOT_VERSION", '"1.0.0"')],
    ),
]

setup(
    ext_modules=ext_modules,
    cmdclass={"build_ext": build_ext},
)
