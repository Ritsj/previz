#include "film.hpp"

// THE LAST ROOM  /  23 s trailer, six shots. See productions/tavern/script.md.
// Exterior: the tavern front faces +Z at z = -4.
// Interior: the door is at z = 0, the room runs to z = -10, x from -5 to 5.
namespace {
constexpr C wall = 0x8a7a63, timber = 0x4a3524, roof = 0x5b2f2a, door = 0x6b4a2e;
constexpr C stone = 0x9c9a92, cloak = 0x2f4a3a, skin = 0xd9a88a, lamp = 0xffc45a;
constexpr C plaster = 0x9a8b74, floorboards = 0x5a4430, coat = 0x7a2622, beard = 0xe8e4dc;
constexpr C fire = 0xff8a2a, paper = 0xd8c9a0;

// --- the traveller -------------------------------------------------------
struct Pose { V at; double heading, step, hood; };  // hood: 0 up, 1 down

void traveller(Scene& s, Pose p) {
    Frame body{p.at + V{0, .03 * abs(p.step), 0}, ry(p.heading)};
    s.group = LEAD;
    s.tube(body({0, .05, 0}), body({0, 1.45, 0}), .38, .22, cloak, 10);       // cloak
    s.ball(body, {0, 1.62, 0}, {.14, .18, .15}, skin, {}, 12);                // head
    s.ball(body, {0, 1.66, -.07}, {.15, .1, .13}, 0x2a2420, {}, 10);          // short dark hair
    // The hood slides back off the head and settles on the shoulders.
    const V hood = mix(V{0, 1.68, -.03}, V{0, 1.42, -.2}, p.hood);
    s.ball(body, hood, mix(V{.2, .22, .2}, V{.22, .12, .16}, p.hood), cloak, {}, 12);
    s.box(body, {.12, .45, .18 * p.step}, {.12, .9, .14}, 0x222222);           // legs
    s.box(body, {-.12, .45, -.18 * p.step}, {.12, .9, .14}, 0x222222);
    s.box(body, {.35, .95, -.1}, {.3, .4, .25}, timber);                       // satchel
}

double stride(double sec, double stopAt) {
    return sin(sec * 2 * pi * 1.6) * (1 - smooth(stopAt - .4, stopAt, sec));
}

// --- exterior: shots 1-2 ---------------------------------------------------
V street(double sec) { return mix(V{-5.5, 0, 1.8}, V{1.0, 0, -3.1}, smooth(.2, 7.0, sec)); }

void exterior(Scene& s, double sec) {
    s.sun = {-.45, .7, .55};
    s.high = {70, 95, 140};
    s.low = {235, 170, 120};
    s.farFog = 120;
    s.group = GROUND;
    s.box({}, {0, -.1, 0}, {60, .2, 60}, stone);
    s.group = SET;
    s.box({}, {0, 2.5, -7}, {10, 5, 6}, wall);
    s.box({}, {0, 5.6, -7}, {10.8, .5, 7}, roof);
    s.box({}, {0, 6.6, -7}, {10, 1.6, 5}, roof, {}, {1, 1, .35});
    for (double x : {-4.8, -1.8, 2.4, 4.8}) s.box({}, {x, 2.5, -3.95}, {.25, 5, .12}, timber);
    s.box({}, {0, 2.9, -3.95}, {10, .22, .14}, timber);
    s.box({}, {-3.3, 1.7, -3.97}, {1.2, 1.0, .1}, 0x2a3440);
    s.box({}, {3.6, 1.7, -3.97}, {1.0, 1.0, .1}, 0x2a3440);
    s.box({}, {-1.2, 3.5, -3.5}, {1.3, .7, .08}, timber);
    s.tube({-1.2, 4.0, -3.95}, {-1.2, 4.0, -3.45}, .03, .03, timber);
    s.group = PROP;
    s.ball({}, {2.2, 2.4, -3.75}, {.16, .2, .16}, lamp);
    s.box({}, {-4.2, .45, -2.9}, {.8, .9, .8}, timber);
    s.box({}, {-3.3, .45, -3.1}, {.8, .9, .8}, timber);
    s.box({}, {1.05, 1.15, -3.985}, {1.2, 2.3, .02}, 0x120d0a);              // dark doorway
    Frame hinge{{.45, 0, -3.95}, ry(smooth(6.6, 7.8, sec) * 1.35)};
    s.box(hinge, {.6, 1.15, 0}, {1.2, 2.3, .12}, door);
    s.box({}, {1.05, 2.4, -3.92}, {1.5, .2, .2}, timber);
}

// --- interior: shots 3-6 ---------------------------------------------------
V inside(double sec) { return mix(V{0, 0, .4}, V{0, 0, -1.9}, smooth(8.2, 11.4, sec)); }

void stranger(Scene& s, double lookUp, double hand) {
    const V seat{2.6, 0, -8.4};
    s.group = SECOND;
    s.box({}, seat + V{0, .5, .05}, {.55, .1, .5}, timber);                    // stool
    s.tube(seat + V{0, .55, 0}, seat + V{0, 1.25, 0}, .3, .2, coat, 10);       // seated body
    Frame head{seat + V{0, 1.42, 0}, rx(-.35 + .35 * lookUp)};               // head down, then up
    s.ball(head, {0, 0, 0}, {.14, .17, .15}, skin, {}, 12);
    s.ball(head, {0, -.1, .1}, {.12, .12, .08}, beard, {}, 10);              // white beard
    s.ball(head, {0, .1, -.02}, {.15, .07, .14}, beard, {}, 10);             // white hair
    // Right arm pushes the map across the table.
    const V shoulder = seat + V{.25, 1.15, .1};
    const V palm = seat + V{.2, .84, mix(.45, 1.05, hand)};
    s.tube(shoulder, palm, .07, .06, coat, 6);
    s.ball({}, palm, {.06, .04, .08}, skin, {}, 8);
}

void interior(Scene& s, double sec) {
    s.sun = {.3, .8, .5};
    s.high = {40, 35, 30};
    s.low = {120, 80, 50};
    s.farFog = 40;
    s.group = GROUND;
    s.box({}, {0, -.1, -5}, {10, .2, 10}, floorboards);
    s.group = SET;
    s.box({}, {0, 1.6, -10}, {10, 3.2, .2}, plaster);                         // back wall
    s.box({}, {-5, 1.6, -5}, {.2, 3.2, 10}, plaster);
    s.box({}, {5, 1.6, -5}, {.2, 3.2, 10}, plaster);
    s.box({}, {-2.8, 1.6, 0}, {4.4, 3.2, .2}, plaster);                       // front wall, left of door
    s.box({}, {3.1, 1.6, 0}, {3.8, 3.2, .2}, plaster);                        // right of door
    s.box({}, {.6, 2.75, 0}, {1.2, .9, .2}, plaster);                         // above door
    s.box({}, {0, 3.25, -5}, {10, .1, 10}, 0x3a2a1c);                         // ceiling
    for (double z : {-1.5, -4.0, -6.5, -9.0}) s.box({}, {0, 3.1, z}, {10, .2, .25}, timber);
    // Fireplace on the back wall, right.
    s.box({}, {3.6, 1.1, -9.6}, {1.8, 2.2, .7}, stone);
    s.box({}, {3.6, .55, -9.25}, {1.0, .8, .1}, 0x120a06);
    s.group = FX;
    s.ball({}, {3.6, .45, -9.3}, {.35, .25, .15}, fire);
    s.group = PROP;
    for (V t : {V{-2.5, 0, -3.5}, V{-2.5, 0, -7}, V{.2, 0, -5.5}}) {          // empty tables
        s.box({}, t + V{0, .75, 0}, {1.4, .08, 1}, timber);
        s.box({}, t + V{0, .37, 0}, {.15, .74, .15}, timber);
    }
    const V table{2.6, 0, -7.6};                                              // the stranger's table
    s.box({}, table + V{0, .75, 0}, {1.4, .08, 1.1}, timber);
    s.box({}, table + V{0, .37, 0}, {.15, .74, .15}, timber);
    s.ball({}, table + V{-.45, .86, .2}, {.05, .08, .05}, lamp);              // candle
    // Shot 6: the folded map slides toward the empty chair.
    const double hand = smooth(19.6, 22.2, sec);
    s.box({}, table + V{.2, .8, mix(-.35, .25, hand)}, {.45, .02, .32}, paper);
    stranger(s, smooth(14.2, 15.6, sec), hand);
}

// --- shots -----------------------------------------------------------------
void square(Scene& s, Beat& t) {                       // 1: wide, slow push in
    exterior(s, t.seconds);
    s.camera(mix(V{7.5, 2.4, 10}, V{5.2, 2.0, 7.2}, smooth(0, 1, t.u)), {-.5, 1.6, -3.5}, 26);
    if (s.empty) return;
    traveller(s, {street(t.seconds), atan2(6.5, -4.9), stride(t.seconds, 7.0), 0});
}

void doorstep(Scene& s, Beat& t) {                     // 2: over the shoulder, door opens
    exterior(s, t.seconds);
    const V p = street(t.seconds);
    s.camera(p + V{-1.3, 2.0, 3.2}, V{1.0, 1.3, -4.2}, 30);
    if (s.empty) return;
    traveller(s, {p, atan2(6.5, -4.9), stride(t.seconds, 7.0), 0});
}

void threshold(Scene& s, Beat& t) {                    // 3: from inside, she steps in
    interior(s, t.seconds);
    s.camera(mix(V{-1.4, 1.6, -5.2}, V{-1.8, 1.7, -6.4}, smooth(0, 1, t.u)), {0, 1.3, 0}, 30);
    if (s.empty) return;
    traveller(s, {inside(t.seconds), pi, stride(t.seconds, 11.4), 0});
}

void hood(Scene& s, Beat& t) {                         // 4: medium front, the hood comes down
    interior(s, t.seconds);
    s.camera(mix(V{.3, 1.55, -4.4}, V{.25, 1.55, -4.0}, t.u), {0, 1.45, -1.9}, 45);
    if (s.empty) return;
    traveller(s, {inside(t.seconds), pi, 0, smooth(12.6, 14.2, t.seconds)});
}

void corner(Scene& s, Beat& t) {                       // 5: dolly in on the stranger
    interior(s, t.seconds);
    s.camera(mix(V{.2, 1.6, -3.6}, V{1.6, 1.4, -6.0}, smooth(0, 1, t.u)), {2.6, 1.2, -8.3}, 35);
    if (s.empty) return;
    traveller(s, {inside(t.seconds), pi, 0, 1});
}

void map(Scene& s, Beat& t) {                          // 6: the map across the table
    interior(s, t.seconds);
    s.camera(mix(V{2.5, 2.0, -5.9}, V{2.55, 1.85, -6.2}, t.u), {2.6, .8, -7.5}, 32);
}
} // namespace

const Film film{24, {{"Square", 96, square}, {"Doorstep", 96, doorstep}, {"Threshold", 96, threshold},
                     {"Hood", 72, hood}, {"Stranger", 96, corner}, {"Map", 96, map}}};
