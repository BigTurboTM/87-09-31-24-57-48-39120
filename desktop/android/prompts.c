/* Two things that Waydroid's hwcomposer, which puts Android's picture on the desktop, needs
 * help with. Android looks for a hwcomposer in /odm first, finds this there, and loads
 * Waydroid's as this needs it. The functions below then come before the same ones there and
 * in Android's libhidlbase. Should a later Waydroid go about it in another way, then this
 * changes nothing.
 *
 * 1. Android's own prompts: the one for its PIN, and the offer to save a password.
 *
 * Waydroid makes a window for each app's task, whose layers Android calls "TID:<task>#...".
 * A prompt of Android itself belongs to no task. It isn't shown then, while it takes every
 * tap and key. This gives such a layer a task of its own, 0, which no app has. The window
 * is "waydroid.prompt".
 *
 * 2. Android's scale. Waydroid asks the desktop for it once, as Android starts, and gets 2.25.
 * The apps get their sizes with that. But it also takes the rounded scale, 3, which every
 * screen says again when it is turned, turned on or gets another scale. From then on it
 * showed everything at 3, so that apps only filled the upper left three quarters of their
 * windows. Here it doesn't hear of the rounded one any more once it knows the real one. */

typedef unsigned long size_t;

/* android::hardware::hidl_string */
struct hidl_string {
    const char *text;
    unsigned int size;
};

/* std::string, as Android's libc++ has it. A short one is inside, and the lowest bit of
 * the first byte tells them apart. */
struct string {
    union {
        struct {
            size_t capacity, size;
            char *text;
        } large;
        struct {
            unsigned char size;
            char text[23];
        } small;
    };
};

void *_Znwm(size_t size);

static const char TASK[] = "TID:0#prompt/";

static int starts(const char *text, size_t size, const char *with) {
    for (; *with; text++, size--, with++)
        if (!size || *text != *with)
            return 0;
    return 1;
}

/* Android puts # and a number behind each name. The offer to save a password has no name. */
static int prompt(const char *text, size_t size) {
    return starts(text, size, "#") || starts(text, size, "BiometricPrompt#");
}

/* hidl_string::operator std::string() const */
__attribute__((visibility("default")))
struct string _ZNK7android8hardware11hidl_stringcvNSt3__112basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEEEv(
        const struct hidl_string *from) {
    struct string to;
    size_t before = prompt(from->text, from->size) ? sizeof(TASK) - 1 : 0;
    size_t size = before + from->size;
    volatile char *text; /* So that this doesn't become a call to memcpy. */

    if (size < sizeof(to.small.text)) {
        to.large.capacity = to.large.size = 0;
        to.large.text = 0;
        to.small.size = size << 1;
        text = to.small.text;
    } else {
        size_t capacity = (size + 16) & ~(size_t)15;
        to.large.capacity = capacity | 1;
        to.large.size = size;
        text = to.large.text = _Znwm(capacity);
    }
    for (size_t i = 0; i < size; i++)
        text[i] = i < before ? TASK[i] : from->text[i - before];
    text[size] = 0;
    return to;
}

/* In Android's libdl. Like this, a function that a later Waydroid lacks is no error. */
void *dlsym(void *library, const char *name);
#define NEXT ((void *)-1L)

typedef void function(void);
typedef void rounded_scale(void *data, void *output, int scale);
typedef void real_scale(void *data, void *object, unsigned int scale);

static int known;
static rounded_scale *take_rounded;
static real_scale *take_real;

static void rounded(void *data, void *output, int scale) {
    if (!known)
        take_rounded(data, output, scale);
}

static void real(void *data, void *object, unsigned int scale) {
    known = 1;
    take_real(data, object, scale);
}

static int same(const char *a, const char *b) {
    for (; *a && *a == *b; a++, b++)
        ;
    return *a == *b;
}

/* Waydroid says here which of its functions hear what the desktop says about an object. */
__attribute__((visibility("default")))
int wl_proxy_add_listener(void *object, function **functions, void *data) {
    static function *output[4], *scale[1];
    const char *(*kind)(void *) = (const char *(*)(void *))dlsym(NEXT, "wl_proxy_get_class");
    int (*next)(void *, function **, void *) =
        (int (*)(void *, function **, void *))dlsym(NEXT, "wl_proxy_add_listener");

    if (kind && same(kind(object), "wl_output")) {
        /* Its place, mode, end and scale. Waydroid asks for no newer version that has more. */
        for (int i = 0; i < 3; i++)
            output[i] = functions[i];
        take_rounded = (rounded_scale *)functions[3];
        output[3] = (function *)rounded;
        functions = output;
    } else if (kind && same(kind(object), "wp_fractional_scale_v1")) {
        take_real = (real_scale *)functions[0];
        scale[0] = (function *)real;
        functions = scale;
    }
    return next(object, functions, data);
}
