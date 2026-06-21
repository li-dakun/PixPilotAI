cmake_minimum_required(VERSION 3.18)
project(pixpilot_plugin_sdk LANGUAGES CXX)

add_library(pixpilot_plugin_host STATIC src/plugin_loader.cpp)
target_include_directories(pixpilot_plugin_host PUBLIC include)
target_compile_features(pixpilot_plugin_host PUBLIC cxx_std_17)
set_target_properties(pixpilot_plugin_host PROPERTIES POSITION_INDEPENDENT_CODE ON)

if(UNIX AND NOT APPLE)
  target_link_libraries(pixpilot_plugin_host PRIVATE dl)
endif()
