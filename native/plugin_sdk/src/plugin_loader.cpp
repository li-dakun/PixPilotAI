#include "pixpilot_plugin.h"

#include <stdexcept>
#include <string>

#if defined(_WIN32)
#include <windows.h>
#else
#include <dlfcn.h>
#endif

namespace pixpilot {

class PluginLibrary {
public:
    explicit PluginLibrary(const char *path) {
#if defined(_WIN32)
        handle_ = LoadLibraryA(path);
        if (!handle_) throw std::runtime_error("unable to load plugin library");
        auto symbol = reinterpret_cast<PixPilotGetPluginApiFn>(GetProcAddress(
            static_cast<HMODULE>(handle_), "pixpilot_get_plugin_api"));
#else
        handle_ = dlopen(path, RTLD_NOW | RTLD_LOCAL);
        if (!handle_) {
            const char *message = dlerror();
            throw std::runtime_error(message ? message : "unable to load plugin library");
        }
        auto symbol = reinterpret_cast<PixPilotGetPluginApiFn>(dlsym(handle_, "pixpilot_get_plugin_api"));
#endif
        if (!symbol) throw std::runtime_error("missing pixpilot_get_plugin_api export");
        api_ = symbol(PIXPILOT_PLUGIN_ABI_VERSION);
        if (!api_ || api_->abi_version != PIXPILOT_PLUGIN_ABI_VERSION || !api_->id ||
            !api_->name || !api_->create || !api_->process || !api_->destroy) {
            throw std::runtime_error("incompatible PixPilot plugin ABI");
        }
    }

    PluginLibrary(const PluginLibrary &) = delete;
    PluginLibrary &operator=(const PluginLibrary &) = delete;

    ~PluginLibrary() {
#if defined(_WIN32)
        if (handle_) FreeLibrary(static_cast<HMODULE>(handle_));
#else
        if (handle_) dlclose(handle_);
#endif
    }

    const PixPilotPluginApi *api() const noexcept { return api_; }

private:
    void *handle_ = nullptr;
    const PixPilotPluginApi *api_ = nullptr;
};

} // namespace pixpilot
