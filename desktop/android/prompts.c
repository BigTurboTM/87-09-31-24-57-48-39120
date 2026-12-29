/* Shows Android's own prompts on the desktop: the one for its PIN, and the offer to save
 * a password.
 *
 * Waydroid makes a window for each app's task, whose layers Android calls "TID:<task>#...".
 * A prompt of Android itself belongs to no task. It isn't shown then, while it takes every
 * tap and key. This gives such a layer a task of its own, 0, which no app has. The window
 * is "waydroid.prompt".
 *
 * Android looks for a hwcomposer in /odm first, finds this there, and loads Waydroid's as
 * this needs it. The function below, which reads the names of the layers, then comes before
 * the one in Android's libhidlbase. Should a later Waydroid read them in another way, then
 * this changes nothing. */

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
