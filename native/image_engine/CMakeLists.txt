# 备用/IDE 构建路径（主构建用 setup.py，免 CMake）。
# 使用：cmake -B build -DPYBIND11_FINDPYTHON=ON && cmake --build build
cmake_minimum_required(VERSION 3.18)
project(pixpilot_image_engine LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(pybind11 CONFIG REQUIRED)
pybind11_add_module(pixpilot_image_engine src/image_engine.cpp)
target_compile_definitions(pixpilot_image_engine PRIVATE PIXPILOT_VERSION="1.0.0")
