#ifndef PIXPILOT_PLUGIN_H
#define PIXPILOT_PLUGIN_H

#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32)
#define PIXPILOT_EXPORT __declspec(dllexport)
#else
#define PIXPILOT_EXPORT __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define PIXPILOT_PLUGIN_ABI_VERSION 1u

typedef enum PixPilotPixelFormat {
    PIXPILOT_RGB_U8 = 1,
    PIXPILOT_RGBA_U8 = 2,
    PIXPILOT_RGB_F32 = 3
} PixPilotPixelFormat;

typedef struct PixPilotImageView {
    void *data;
    uint32_t width;
    uint32_t height;
    size_t row_bytes;
    PixPilotPixelFormat format;
} PixPilotImageView;

typedef struct PixPilotHostApi {
    uint32_t abi_version;
    void (*log)(int level, const char *message);
    void *(*allocate)(size_t bytes);
    void (*release)(void *pointer);
} PixPilotHostApi;

typedef struct PixPilotPluginApi {
    uint32_t abi_version;
    const char *id;
    const char *name;
    const char *vendor;
    const char *version;
    /* UTF-8 JSON，结构与 pixpilot-plugin.json 的 schema 字段一致。 */
    const char *parameter_schema_json;
    void *(*create)(const PixPilotHostApi *host);
    int (*process)(void *instance, const PixPilotImageView *input,
                   PixPilotImageView *output, const char *parameters_json,
                   char *error_message, size_t error_capacity);
    void (*destroy)(void *instance);
} PixPilotPluginApi;

typedef const PixPilotPluginApi *(*PixPilotGetPluginApiFn)(uint32_t host_abi_version);

/* 每个原生插件只需导出此符号。宿主会先校验 ABI，再创建实例。 */
PIXPILOT_EXPORT const PixPilotPluginApi *pixpilot_get_plugin_api(uint32_t host_abi_version);

#ifdef __cplusplus
}
#endif

#endif
