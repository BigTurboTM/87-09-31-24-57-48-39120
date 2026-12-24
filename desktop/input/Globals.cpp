#include "Globals.h"

#include <QGuiApplication>
#include <cstring>
#include <wayland-client.h>

namespace {

struct Request {
    const wl_interface *interface;
    uint32_t version;
    void *proxy = nullptr;
};

const wl_registry_listener registryListener = {
    .global = [](void *data, wl_registry *registry, uint32_t name, const char *interface, uint32_t version) {
        auto *request = static_cast<Request *>(data);
        if (!request->proxy && !strcmp(interface, request->interface->name) && version >= request->version)
            request->proxy = wl_registry_bind(registry, name, request->interface, request->version);
    },
    .global_remove = [](void *, wl_registry *, uint32_t) {},
};

} // namespace

void *Globals::bind(const wl_interface *interface, uint32_t version) {
    auto *app = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
    if (!app)
        return nullptr;

    // Qt reads the connection too, so ask on a queue of our own.
    wl_display *display = app->display();
    wl_event_queue *queue = wl_display_create_queue(display);
    auto *wrapped = static_cast<wl_display *>(wl_proxy_create_wrapper(display));
    wl_proxy_set_queue(reinterpret_cast<wl_proxy *>(wrapped), queue);
    wl_registry *registry = wl_display_get_registry(wrapped);
    wl_proxy_wrapper_destroy(wrapped);
    Request request{.interface = interface, .version = version};
    wl_registry_add_listener(registry, &registryListener, &request);
    wl_display_roundtrip_queue(display, queue);
    wl_registry_destroy(registry);
    if (request.proxy)
        wl_proxy_set_queue(static_cast<wl_proxy *>(request.proxy), nullptr);
    wl_event_queue_destroy(queue);
    return request.proxy;
}
