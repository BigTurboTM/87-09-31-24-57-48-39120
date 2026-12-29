/* Three things that Waydroid's hwcomposer, which puts Android's picture on the desktop, needs
 * help with. Android looks for a hwcomposer in /odm first, finds this there, and loads
 * Waydroid's as this needs it. The functions below then come before the same ones there.
 * Should a later Waydroid go about it in another way, then this changes nothing.
 *
 * 1. Android's own prompts: the one for its PIN, and the offer to save a password.
 *
 * Waydroid makes a window for each app's task, whose layers Android calls "TID:<task>#...".
 * A prompt of Android itself belongs to no task. It isn't shown then, while it takes every
 * tap and key. This gives such a layer a task of its own, 0, which no app has. The window
 * is "waydroid.prompt".
 *
 * 2. Videos and web pages. Many apps show them in a layer of their own, below the hole that
 * their window has there. Waydroid's Android puts the task before its name only if the app
 * made it in the plainest way. Otherwise the name begins with the app alone, or says nothing
 * at all, and only the hole was seen. This gives such a layer the task of the app's window.
 *
 * 3. Android's scale. Waydroid asks the desktop for it once, as Android starts, and gets 2.25.
 * The apps get their sizes with that. But it also takes the rounded scale, 3, which every
 * screen says again when it is turned, turned on or gets another scale. From then on it
 * showed everything at 3, so that apps only filled the upper left three quarters of their
 * windows. Here it doesn't hear of the rounded one any more once it knows the real one. */

typedef unsigned long size_t;

/* In Android's libdl. Like this, a function that a later Waydroid lacks is no error. */
void *dlsym(void *library, const char *name);
#define NEXT ((void *)-1L)

/* What a function returns goes right to its caller, without a copy here. */
#if __clang__
#define LAST __attribute__((musttail))
#else
#define LAST
#endif

/* android::hardware::hidl_string */
struct hidl_string {
    const char *text;
    unsigned int size;
    _Bool owned;
};

/* What setLayerName returns. The caller has the space for it, and Waydroid's function fills
 * less than this. */
struct result {
    long space[32];
};
typedef struct result set_name(void *display, unsigned int place, const struct hidl_string *name);
#define SET_NAME "_ZN6vendor8waydroid7display4V1_214implementation15WaydroidDisplay12setLayerNameEjRKN7android8hardware11hidl_stringE"

/* A layer. Android tells the names by their place, from the lowest up, and only those that
 * changed. */
#define PLACES 256
#define NAME 256
#define TASK 16
static struct layer {
    unsigned int size;
    char text[NAME];
    /* The task that was put before it: "TID:<task>#". */
    char task[TASK];
} layers[PLACES];

static int starts(const struct layer *layer, const char *with) {
    unsigned int i = 0;
    for (; with[i]; i++)
        if (i >= layer->size || layer->text[i] != with[i])
            return 0;
    return 1;
}

/* How long the start of the name is, up to and with this character. 0 if it has none. */
static unsigned int until(const struct layer *layer, char end) {
    for (unsigned int i = 0; i < layer->size; i++)
        if (layer->text[i] == end)
            return i + 1;
    return 0;
}

/* The next layer in this direction that has a task. With an app, one of the same app.
 * The status bar is above all apps, also while it is hidden. What is told above it can be
 * gone, as Android doesn't say that the highest places are empty now. */
static const struct layer *next_with_task(unsigned int place, int step, unsigned int app) {
    for (unsigned int i = place + step; i < PLACES; i += step) {
        const struct layer *other = &layers[i];
        unsigned int from = starts(other, "TID:") ? until(other, '#') : 0, same = 0;
        if (starts(other, "StatusBar#"))
            break;
        if (!from || from >= TASK || other->size - from < app)
            continue;
        while (same < app && other->text[from + same] == layers[place].text[same])
            same++;
        if (same == app)
            return other;
    }
    return 0;
}

static int same_task(const struct layer *a, const struct layer *b) {
    for (unsigned int i = 0; a->text[i] == b->text[i]; i++)
        if (a->text[i] == '#')
            return 1;
    return 0;
}

/* What belongs before the name. */
static void find_task(unsigned int place, char task[TASK]) {
    const struct layer *layer = &layers[place], *owner = 0;
    static const char PROMPT[] = "TID:0#prompt/";
    unsigned int size = 0;

    /* Android puts # and a number behind each name. The offer to save a password has no name. */
    if (starts(layer, "#") || starts(layer, "BiometricPrompt#")) {
        for (; PROMPT[size]; size++)
            task[size] = PROMPT[size];
    /* Waydroid knows Android's keyboard, and nobody misses the title bar. */
    } else if (layer->size && !starts(layer, "TID:") && !starts(layer, "InputMethod#") && !starts(layer, "Caption of Task=")) {
        unsigned int app = until(layer, '/');
        /* The window with the hole is above. If the app has several, the next one is it. */
        if (app && !(owner = next_with_task(place, 1, app)))
            owner = next_with_task(place, -1, app);
        /* Whatever is between two layers of a task belongs to it. The lowest one of each is
         * its background. */
        if (!owner) {
            const struct layer *below = next_with_task(place, -1, 0);
            owner = next_with_task(place, 1, 0);
            if (!owner || !below || !same_task(owner, below))
                owner = 0;
        }
        for (unsigned int end = owner ? until(owner, '#') : 0; size < end; size++)
            task[size] = owner->text[size];
    }
    task[size] = 0;
}

/* True if it is another one than before. */
static int update_task(unsigned int place) {
    struct layer *layer = &layers[place];
    char task[TASK];
    int changed = 0;

    find_task(place, task);
    for (unsigned int i = 0; i < TASK; i++) {
        changed |= task[i] != layer->task[i];
        layer->task[i] = task[i];
        if (!task[i])
            break;
    }
    return changed;
}

/* The whole name. */
static void join(const struct layer *layer, char text[TASK + NAME], struct hidl_string *name) {
    unsigned int size = 0;
    for (; layer->task[size]; size++)
        text[size] = layer->task[size];
    for (unsigned int i = 0; i < layer->size; i++)
        text[size++] = layer->text[i];
    text[size] = 0;
    *name = (struct hidl_string){text, size, 0};
}

/* vendor::waydroid::display::V1_2::implementation::WaydroidDisplay::setLayerName */
__attribute__((visibility("default")))
struct result _ZN6vendor8waydroid7display4V1_214implementation15WaydroidDisplay12setLayerNameEjRKN7android8hardware11hidl_stringE(
        void *display, unsigned int place, const struct hidl_string *name) {
    /* Not on the stack, as Waydroid's function is called as the last thing. Android only
     * tells one name at a time. */
    static char text[TASK + NAME];
    static struct hidl_string whole;
    static set_name *next;

    if (!next)
        next = (set_name *)dlsym(NEXT, SET_NAME);
    if (place < PLACES) {
        struct layer *layer = &layers[place];
        layer->size = name->size < NAME ? name->size : NAME;
        for (volatile unsigned int i = 0; i < layer->size; i++)
            layer->text[i] = name->text[i];
        update_task(place);
        /* Those that were told before their app's window. */
        for (unsigned int i = 0; i < PLACES; i++) {
            if (i != place && layers[i].size && update_task(i)) {
                join(&layers[i], text, &whole);
                next(display, i, &whole);
            }
        }
        if (layer->task[0]) {
            join(layer, text, &whole);
            name = &whole;
        }
    }
    LAST return next(display, place, name);
}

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
