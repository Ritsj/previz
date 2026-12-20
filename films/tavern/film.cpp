#include "film.hpp"

// TAVERN  /  A traveller crosses a village square to a tavern; the door opens.
// Shot 1: wide, slow dolly in.  Shot 2 (cut at 2.5 s): over the shoulder.
// Metres, Y up. The tavern front faces +Z at z = -4.
namespace {
constexpr C wall = 0x8a7a63, timber = 0x4a3524, roof = 0x5b2f2a, door = 0x6b4a2e;
constexpr C stone = 0x9c9a92, cloak = 0x2f4a3a, skin = 0xd9a88a, lamp = 0xffc45a;

V walker(double s) {
    // From the left of the square to the doorstep, easing in and out.
    const double k = smooth(.2, 4.3, s);
    return mix(V{-5.5, 0, 1.8}, V{1.0, 0, -3.1}, k);
}

void set(Scene& s, double sec) {
    s.group = GROUND;
    s.box({}, {0, -.1, 0}, {60, .2, 60}, stone);
    s.group = SET;
    s.box({}, {0, 2.5, -7}, {10, 5, 6}, wall);                       // tavern body
    s.box({}, {0, 5.6, -7}, {10.8, .5, 7}, roof, rx(.0));             // eave slab
    s.box({}, {0, 6.6, -7}, {10, 1.6, 5}, roof, {}, {1, 1, .35});     // roof ridge
    for (double x : {-4.8, -1.8, 2.4, 4.8})                           // timber posts
        s.box({}, {x, 2.5, -3.95}, {.25, 5, .12}, timber);
    s.box({}, {0, 2.9, -3.95}, {10, .22, .14}, timber);               // beam
    s.box({}, {-3.3, 1.7, -3.97}, {1.2, 1.0, .1}, 0x2a3440);          // window
    s.box({}, {3.6, 1.7, -3.97}, {1.0, 1.0, .1}, 0x2a3440);
    s.box({}, {-1.2, 3.5, -3.5}, {1.3, .7, .08}, timber);             // hanging sign
    s.tube({-1.2, 4.0, -3.95}, {-1.2, 4.0, -3.45}, .03, .03, timber);
    s.group = PROP;
    s.ball({}, {2.2, 2.4, -3.75}, {.16, .2, .16}, lamp);              // lantern
    s.box({}, {-4.2, .45, -2.9}, {.8, .9, .8}, timber);               // barrels
    s.box({}, {-3.3, .45, -3.1}, {.8, .9, .8}, timber);
    // The door swings inward from 3.6 s.
    const double open = smooth(3.6, 4.8, sec) * 1.35;
    s.box({}, {1.05, 1.15, -3.985}, {1.2, 2.3, .02}, 0x120d0a);      // dark doorway
    Frame hinge{{.45, 0, -3.95}, ry(open)};
    s.box(hinge, {.6, 1.15, 0}, {1.2, 2.3, .12}, door);
    s.box({}, {1.05, 2.4, -3.92}, {1.5, .2, .2}, timber);             // lintel
}

void traveller(Scene& s, double sec) {
    const V p = walker(sec);
    const double heading = atan2(1.0 - -5.5, -3.1 - 1.8);   // the path's direction, also when standing
    const double step = sin(sec * 2 * pi * 1.6) * (1 - smooth(4.0, 4.4, sec));
    Frame body{p + V{0, .03 * abs(step), 0}, ry(heading)};
    s.group = LEAD;
    s.tube(body({0, .05, 0}), body({0, 1.45, 0}), .38, .22, cloak, 10);   // cloak
    s.ball(body, {0, 1.62, 0}, {.15, .19, .16}, skin, {}, 12);            // head
    s.ball(body, {0, 1.68, -.03}, {.2, .22, .2}, cloak, {}, 12);          // hood
    s.box(body, {.12, .45, .18 * step}, {.12, .9, .14}, 0x222222);         // legs
    s.box(body, {-.12, .45, -.18 * step}, {.12, .9, .14}, 0x222222);
    s.box(body, {.35, .95, -.1}, {.3, .4, .25}, timber);                   // satchel
}

void stage(Scene& s, Beat& t) {
    const double sec = t.seconds;
    s.sun = {-.45, .7, .55};
    s.high = {70, 95, 140};
    s.low = {235, 170, 120};   // late afternoon
    s.farFog = 120;
    if (t.shot == 0) {
        const double k = smooth(0, 1, t.u);
        s.camera(mix(V{7.5, 2.4, 10}, V{5.2, 2.0, 7.2}, k), {-.5, 1.6, -3.5}, 26);
    } else {
        const V p = walker(sec);
        s.camera(p + V{-1.3, 2.0, 3.2}, V{1.0, 1.3, -4.2}, 30);
    }
    set(s, sec);
    if (s.empty) return;
    traveller(s, sec);
}
} // namespace

const Film film{24, {{"Wide approach", 60, stage}, {"Over the shoulder", 60, stage}}};
