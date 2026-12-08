"""Town generator v4. One cell = 1 metre. Both the simulation (walls, doors, water, navigation)
and the renderer read the same plan, so they always agree.

Map, west -> east: apartments | residential grid | downtown (Main St, 4 lanes) + civic core |
boulevard with a planted median | more residential | river | county road + farms.
A 4-lane divided highway runs along the north edge and crosses the river on its own bridge.
Downtown blocks have service alleys behind the shops. Parks: a sports park (diamond, courts),
a pond park (water, gazebo) and the church green.

Road kinds: highway, main, boulevard, street, alley, county, dirt.
Building kinds: house (6 styles), apartment, store, pharmacy, gunshop, diner, hardware, bar, barber,
bakery, hospital, police, fire, gas, motel, school, church, restroom, farmhouse, barn.
"""
import json
import numpy as np

W, H = 1000, 540
RIVER = (592, 614)
AVENUES = [(14, "street"), (124, "street"), (234, "street"), (344, "boulevard"), (454, "street"), (564, "street")]
STREETS = [(16, "street"), (82, "street"), (150, "main"), (218, "street"), (284, "street"), (350, "street")]
HIGHWAY_Y = 386
HALF = {"street": 5, "main": 9, "boulevard": 9, "highway": 11, "county": 4, "alley": 3, "dirt": 2}
COUNTY_X = 700
NORTH_ROAD_Y = 470                         # county road through the northern farm belt
BASE = (822, 182, 150, 156)                # x, y, w, h of the National Guard compound (east, past the farms)
BASE_ROAD_X = 895
MAIN_Y = 150
CROSSES_RIVER = {82, 150}

NAMES = {
    "store": ["Corner Market", "Greywater Grocery"], "pharmacy": ["Reyes Pharmacy", "Main St Drugs"],
    "gunshop": ["Madsen Guns & Ammo"], "diner": ["Blue Plate Diner", "Rosie's Diner"], "hardware": ["Hollis Hardware"],
    "bar": ["The Lantern", "Rusty Nail"], "barber": ["Main St Barber"], "bakery": ["Sunrise Bakery"],
}
GLASS_FRONTS = {"store", "pharmacy", "gunshop", "diner", "hardware", "bar", "barber", "bakery", "gas"}
STYLES = ["ranch", "ranch", "colonial", "craftsman", "craftsman", "cape", "modern", "duplex"]


def rect(x, y, w, h):
    return {"x": int(x), "y": int(y), "w": int(w), "h": int(h)}


class Plan:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.buildings, self.lots, self.roads, self.parks, self.fields, self.paved = [], [], [], [], [], []
        self.bridges, self.trees, self.features, self.ponds = [], [], [], []

    # ---------------- buildings & rooms ----------------
    def building(self, kind, x, y, w, h, face, name="", floors=1, back_door=True, style=None):
        """face: side the front door is on ('S' or 'N')."""
        b = {"id": len(self.buildings), "kind": kind, "name": name, "floors": floors, "face": face, "style": style,
             **rect(x, y, w, h), "doors": [], "rooms": [], "partitions": []}
        fx = x + w // 2
        front_y = y if face == "S" else y + h - 1
        back_y = y + h - 1 if face == "S" else y
        b["doors"].append({"x": int(fx), "y": int(front_y), "role": "front"})
        if style == "duplex":
            b["doors"][0]["x"] = int(x + w // 4)
            b["doors"].append({"x": int(x + 3 * w // 4), "y": int(front_y), "role": "front"})
        if back_door:
            bx = x + (w // 4 if kind == "house" else w - 3)
            b["doors"].append({"x": int(bx), "y": int(back_y), "role": "back"})
        getattr(self, "_rooms_" + kind, self._rooms_hall)(b)
        if kind in GLASS_FRONTS:                         # big display windows: the whole front wall but the door
            dxs = {d["x"] + k for d in b["doors"] if d["role"] == "front" for k in (-1, 0, 1, 2)}
            b["windows"] = [[int(xx), int(front_y)] for xx in range(x + 1, x + w - 1) if xx not in dxs]
        self.buildings.append(b)
        return b

    def _split(self, b, frac):
        x, y, w, h = b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2
        fd = max(3, int(h * frac))
        if b["face"] == "S":
            return (x, y, w, fd), (x, y + fd + 1, w, h - fd - 1), y + fd
        return (x, y + h - fd, w, fd), (x, y, w, h - fd - 1), y + h - fd - 1

    def _rooms_house(self, b):
        front, back, wall_y = self._split(b, 0.48)
        b["rooms"].append({"type": "living", **rect(*front)})
        bx, by, bw, bh = back
        k = max(3, int(bw * 0.42)); ba = max(2, int(bw * 0.2))
        b["rooms"].append({"type": "kitchen", **rect(bx, by, k, bh)})
        b["rooms"].append({"type": "bath", **rect(bx + k + 1, by, ba, bh)})
        b["rooms"].append({"type": "bedroom", **rect(bx + k + ba + 2, by, bw - k - ba - 2, bh)})
        b["partitions"].append({"x0": bx, "y0": wall_y, "x1": bx + bw - 1, "y1": wall_y,
                                "gaps": [bx + k // 2, bx + k + ba + 2 + (bw - k - ba - 2) // 2]})
        b["partitions"].append({"x0": bx + k, "y0": by, "x1": bx + k, "y1": by + bh - 1, "gaps": [by + bh // 2]})
        b["partitions"].append({"x0": bx + k + ba + 1, "y0": by, "x1": bx + k + ba + 1, "y1": by + bh - 1, "gaps": []})

    _rooms_farmhouse = _rooms_house

    def _rooms_shop(self, b):
        front, back, wall_y = self._split(b, 0.7)
        b["rooms"].append({"type": "shopfloor", **rect(*front)})
        b["rooms"].append({"type": "storeroom", **rect(*back)})
        b["partitions"].append({"x0": back[0], "y0": wall_y, "x1": back[0] + back[2] - 1, "y1": wall_y, "gaps": [back[0] + back[2] - 3]})

    _rooms_store = _rooms_pharmacy = _rooms_gunshop = _rooms_hardware = _rooms_gas = _rooms_shop

    def _rooms_diner(self, b):
        front, back, wall_y = self._split(b, 0.65)
        b["rooms"].append({"type": "dining", **rect(*front)})
        b["rooms"].append({"type": "kitchen", **rect(*back)})
        b["partitions"].append({"x0": back[0], "y0": wall_y, "x1": back[0] + back[2] - 1, "y1": wall_y, "gaps": [back[0] + back[2] // 2]})

    _rooms_bar = _rooms_bakery = _rooms_barber = _rooms_diner

    def _rooms_corridor(self, b, room_type, cell=7, office_every=4):
        """Rooms either side of a central corridor along x; each room opens onto the corridor."""
        x, y, w, h = b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2
        cy = y + h // 2 - 1
        b["rooms"].append({"type": "corridor", **rect(x, cy, w, 3)})
        for ry, rh, py in ((y, cy - y - 1, cy - 1), (cy + 4, y + h - cy - 4, cy + 3)):
            wall = {"x0": x, "y0": py, "x1": x + w - 1, "y1": py, "gaps": []}
            b["partitions"].append(wall)
            rx, k = x, 0
            while rx + cell <= x + w:
                rw = cell if x + w - (rx + cell) >= cell else x + w - rx
                t = room_type if (office_every == 0 or k % office_every) else "office"
                b["rooms"].append({"type": t, **rect(rx, ry, rw - 1, rh)})
                wall["gaps"].append(rx + rw // 2)
                b["partitions"].append({"x0": rx + rw - 1, "y0": ry, "x1": rx + rw - 1, "y1": ry + rh - 1, "gaps": []})
                rx += rw
                k += 1

    def _rooms_hospital(self, b):
        self._rooms_corridor(b, "ward")

    def _rooms_school(self, b):
        self._rooms_corridor(b, "classroom", 9)

    def _rooms_police(self, b):
        self._rooms_corridor(b, "office", 6, 0)

    def _rooms_apartment(self, b):
        self._rooms_corridor(b, "unit", 7, 0)

    def _rooms_motel(self, b):
        self._rooms_corridor(b, "motelroom", 5, 0)

    def _rooms_fire(self, b):
        front, back, wall_y = self._split(b, 0.68)
        b["rooms"].append({"type": "apparatus", **rect(*front)})
        b["rooms"].append({"type": "office", **rect(*back)})
        b["partitions"].append({"x0": back[0], "y0": wall_y, "x1": back[0] + back[2] - 1, "y1": wall_y, "gaps": [back[0] + 2]})

    def _rooms_hall(self, b):
        b["rooms"].append({"type": "hall", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    _rooms_church = _rooms_restroom = _rooms_hall

    def _rooms_barracks(self, b):
        self._rooms_corridor(b, "bunks", 8, 0)

    def _rooms_hq(self, b):
        self._rooms_corridor(b, "office", 6, 0)

    def _rooms_armory(self, b):
        b["rooms"].append({"type": "armory", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    def _rooms_motorpool(self, b):
        b["rooms"].append({"type": "garagefloor", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    def _rooms_bunker(self, b):
        b["rooms"].append({"type": "bunker", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    def _rooms_coop(self, b):
        b["rooms"].append({"type": "coop", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    def _rooms_compound(self, b):
        b["rooms"].append({"type": "yard", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    def _rooms_barn(self, b):
        b["rooms"].append({"type": "barnfloor", **rect(b["x"] + 1, b["y"] + 1, b["w"] - 2, b["h"] - 2)})

    # ---------------- roads ----------------
    def road(self, kind, axis, c, a0, a1):
        hw = HALF[kind]
        r = {"kind": kind, "axis": axis, **(rect(a0, c - hw, a1 - a0, 2 * hw) if axis == "x" else rect(c - hw, a0, 2 * hw, a1 - a0))}
        self.roads.append(r)
        return r

    # ---------------- layout ----------------
    def generate(self):
        r = self.rng
        for x, kind in AVENUES:
            self.road(kind, "y", x, 0, HIGHWAY_Y - HALF["highway"])
        for y, kind in STREETS:
            self.road(kind, "x", y, 0, W if y in CROSSES_RIVER else RIVER[0] - 6)
        self.road("highway", "x", HIGHWAY_Y, 0, W)
        self.road("county", "y", COUNTY_X, 6, HIGHWAY_Y - HALF["highway"])
        for y in sorted(CROSSES_RIVER) + [HIGHWAY_Y, NORTH_ROAD_Y]:
            hw = HALF["highway"] if y == HIGHWAY_Y else HALF["county"] + 1 if y == NORTH_ROAD_Y else HALF["main" if y == MAIN_Y else "street"]
            self.bridges.append({"road_y": y, **rect(RIVER[0] - 2, y - hw + 1, RIVER[1] - RIVER[0] + 4, 2 * hw - 2)})
        # Sound walls and a tree buffer along the highway.
        self.features.append({"kind": "soundwall", **rect(0, HIGHWAY_Y - HALF["highway"] - 3, RIVER[0] - 4, 1)})

        av = [(x, HALF[k]) for x, k in AVENUES]
        st = [(y, HALF[k]) for y, k in STREETS]
        plan = {(0, 1): "apartments", (0, 2): "apartments", (1, 3): "apartments", (0, 3): "apartments", (4, 3): "apartments",
                (1, 1): "downtown", (2, 2): "downtown", (4, 2): "downtown",
                (1, 2): "park_church", (2, 1): "hospital", (3, 1): "civic", (3, 2): "school",
                (4, 1): "fire_gas", (2, 0): "park_sports", (3, 4): "park_pond"}
        for i in range(len(av) - 1):
            for j in range(len(st) - 1):
                x0, x1 = av[i][0] + av[i][1] + 1, av[i + 1][0] - av[i + 1][1] - 1
                y0, y1 = st[j][0] + st[j][1] + 1, st[j + 1][0] - st[j + 1][1] - 1
                getattr(self, "block_" + plan.get((i, j), "residential"))(x0, y0, x1, y1)
        # Strip between the last street and the highway: trees.
        for _ in range(160):
            self.trees.append([float(r.uniform(4, RIVER[0] - 8)), float(r.uniform(st[-1][0] + st[-1][1] + 3, HIGHWAY_Y - HALF["highway"] - 5))])
        self.farmland()
        self.countryside()
        self.military()
        self.preppers()
        return self

    # ---------------- surrounding area ----------------
    def farmstead(self, x, y, face, name):
        """Farmhouse + barn + silo + chicken coop + fenced pasture with cattle and a chicken run."""
        r = self.rng
        self.building("farmhouse", x, y, 12, 10, face, name=name, style="farm", floors=2)
        bx = x + 18
        self.building("barn", bx, y - (4 if face == "S" else 0), 14, 18, face, name=name + " Barn", back_door=False)
        self.building("coop", x + 36, y + 2, 6, 5, face, name=name + " Coop", back_door=False)
        self.features.append({"kind": "silo", **rect(bx + 16, y + 4, 4, 4)})
        self.features.append({"kind": "chickenrun", **rect(x + 35, y + 8 if face == "S" else y - 7, 10, 6)})
        py = y + 22 if face == "S" else y - 34
        self.features.append({"kind": "pasture", **rect(x - 4, py, 56, 22)})
        for _ in range(12):
            self.trees.append([float(x - 6 + r.uniform(-3, 3)), float(y + r.uniform(-4, 14))])

    def countryside(self):
        r = self.rng
        self.road("county", "x", NORTH_ROAD_Y, 0, W)
        self.road("county", "y", BASE_ROAD_X, HIGHWAY_Y + HALF["highway"], NORTH_ROAD_Y - HALF["county"])
        # Northern farm belt: farmsteads on both sides of the county road, fields between.
        x = 20
        k = 0
        names = ["Bauer", "Kessler", "Moreno", "Whitfield", "Lindqvist", "Ochoa", "Pruitt", "Dawes"]
        while x < W - 90:
            face = "S" if k % 2 == 0 else "N"
            if face == "S":
                self.farmstead(x, NORTH_ROAD_Y + HALF["county"] + 6, "S", names[k % len(names)] + " Farm")
            else:
                self.farmstead(x, NORTH_ROAD_Y - HALF["county"] - 16, "N", names[k % len(names)] + " Farm")
            fx = x + 60
            for fy in ((NORTH_ROAD_Y + 8, 40), (HIGHWAY_Y + HALF["highway"] + 4, NORTH_ROAD_Y - HIGHWAY_Y - HALF["highway"] - 10)):
                self.fields.append({"kind": str(r.choice(["corn", "wheat", "soy", "pasture"])), **rect(fx, fy[0], 50, fy[1])})
            x += 120
            k += 1
        # Woods: around the base and along the east edge.
        for (fx, fy, fw, fh) in ((790, 20, 205, 115), (980, 170, 18, 190), (785, 168, 30, 190)):
            self.features.append({"kind": "forest", **rect(fx, fy, fw, fh)})
            for _ in range(int(fw * fh / 45)):
                self.trees.append([float(r.uniform(fx, fx + fw)), float(r.uniform(fy, fy + fh))])

    def military(self):
        """National Guard compound: fence + gate, barracks, HQ, armory, motor pool, guard towers, helipad."""
        x, y, w, h = BASE
        comp = self.building("compound", x, y, w, h, "N", name="Camp Greywater (National Guard)", back_door=False)
        gx = BASE_ROAD_X
        comp["doors"] = [{"x": int(gx - 3 + k), "y": int(y + h - 1), "role": "front"} for k in range(6)]
        self.road("county", "y", BASE_ROAD_X, y + h, HIGHWAY_Y - HALF["highway"])
        self.building("hq", x + 10, y + h - 30, 30, 16, "N", name="Battalion HQ", floors=2)
        self.building("barracks", x + 50, y + h - 30, 44, 14, "N", name="Barracks A", floors=2)
        self.building("barracks", x + 50, y + h - 56, 44, 14, "N", name="Barracks B", floors=2)
        self.building("armory", x + 10, y + h - 56, 16, 12, "N", name="Armory", back_door=False)
        self.building("motorpool", x + 100, y + 14, 40, 20, "N", name="Motor Pool")
        self.paved.append({"kind": "apron", **rect(x + 4, y + 4, w - 8, 60)})
        self.features.append({"kind": "helipad_ground", **rect(x + 20, y + 20, 18, 18)})
        self.features.append({"kind": "motorpool_vehicles", **rect(x + 60, y + 8, 36, 30)})
        for (tx, ty) in ((x + 2, y + 2), (x + w - 6, y + 2), (x + 2, y + h - 6), (x + w - 6, y + h - 6)):
            self.features.append({"kind": "guardtower", **rect(tx, ty, 4, 4)})
        self.features.append({"kind": "flagpole", **rect(gx + 8, y + h - 10, 1, 1)})

    def preppers(self):
        """Three households that saw this coming (sort of): a steel-doored bunker in the backyard."""
        r = self.rng
        lots = {l["building"]: l for l in self.lots}
        cands = []
        for b in self.buildings:
            if b["kind"] != "house" or b["id"] not in lots:
                continue
            l = lots[b["id"]]
            back = (l["y"] + l["h"]) - (b["y"] + b["h"]) if l["face"] == "S" else b["y"] - l["y"]
            if back >= 9:
                cands.append(b)
        for b in [cands[i] for i in r.choice(len(cands), min(3, len(cands)), replace=False)]:
            l = lots[b["id"]]
            bx = l["x"] + 2
            by = l["y"] + l["h"] - 7 if l["face"] == "S" else l["y"] + 1
            bk = self.building("bunker", bx, by, 7, 6, "N" if l["face"] == "S" else "S", name="Bunker", back_door=False)
            bk["owner"] = b["id"]
            b["prepper"] = True
            l["bunker"] = bk["id"]

    def block_residential(self, x0, y0, x1, y1):
        """Two rows of lots back to back; each house gets a style."""
        r = self.rng
        mid = (y0 + y1) // 2
        for face, ly0, ly1 in (("S", y0, mid), ("N", mid + 1, y1)):
            x = x0
            while True:
                style = str(r.choice(STYLES))
                lw = int(r.integers(16, 22)) if style != "duplex" else int(r.integers(20, 24))
                if x + lw > x1:
                    break
                depth = ly1 - ly0
                if style == "ranch":
                    hw, hd = int(r.integers(12, min(lw - 2, 16) + 1)), int(r.integers(8, 10))
                elif style in ("colonial", "duplex"):
                    hw, hd = int(r.integers(10, min(lw - 3, 14) + 1)), int(r.integers(8, 10))
                else:
                    hw, hd = int(r.integers(9, min(lw - 4, 12) + 1)), int(r.integers(8, 11))
                floors = {"ranch": 1, "colonial": 2, "craftsman": 1, "cape": 1, "modern": 2, "duplex": 2}[style]
                setback = int(r.integers(5, 8))
                garage = style != "duplex" and lw - hw >= 6 and r.random() < 0.75
                hx = x + (1 if garage else (lw - hw) // 2)
                hy = ly0 + setback if face == "S" else ly1 - setback - hd
                b = self.building("house", hx, hy, hw, hd, face, floors=floors, style=style)
                lot = {"building": b["id"], "face": face, **rect(x, ly0, lw, depth)}
                if garage:
                    gw = 5 if lw - hw < 9 else 7                     # single or double garage
                    gx = hx + hw
                    gy = hy if face == "S" else hy + hd - 6
                    lot["garage"] = rect(gx, gy, gw, 6)
                    lot["driveway"] = rect(gx, ly0 - 1, gw, gy - ly0 + 1) if face == "S" else rect(gx, gy + 6, gw, ly1 - gy - 5)
                else:
                    lot["driveway"] = None
                lot["paths"] = []
                for d in b["doors"]:
                    if d["role"] == "front":
                        lot["paths"].append(rect(d["x"], ly0 - 1, 1, hy - ly0 + 1) if face == "S" else rect(d["x"], hy + hd, 1, ly1 - hy - hd + 1))
                self.lots.append(lot)
                x += lw

    def block_downtown(self, x0, y0, x1, y1):
        """Attached 2-3 storey storefronts on Main St, a service alley behind, then parking."""
        r = self.rng
        faces_main = "S" if abs(y0 - MAIN_Y) < abs(y1 - MAIN_Y) else "N"
        kinds = ["store", "pharmacy", "gunshop", "diner", "hardware", "bar", "barber", "bakery", "diner", "bar"]
        r.shuffle(kinds)
        depth = 18
        x = x0 + 1
        for k in kinds:
            w = int(r.integers(9, 15))
            if x + w > x1 - 1:
                break
            y = y0 if faces_main == "S" else y1 - depth
            self.building(k, x, y, w, depth, faces_main, name=str(r.choice(NAMES[k])), floors=int(r.choice([2, 2, 3])))
            x += w
        ay = y0 + depth + 4 if faces_main == "S" else y1 - depth - 4
        self.road("alley", "x", ay, x0, x1)
        py = ay + HALF["alley"] + 1 if faces_main == "S" else y0 + 1
        ph = (y1 - (ay + HALF["alley"] + 1)) if faces_main == "S" else (ay - HALF["alley"] - 1 - y0 - 1)
        self.paved.append({"kind": "parking", **rect(x0 + 2, py, x1 - x0 - 4, ph - 1)})

    def block_apartments(self, x0, y0, x1, y1):
        """Mid-rise apartment blocks facing the streets, parking and a courtyard between."""
        r = self.rng
        bw = min(46, (x1 - x0) - 10)
        names = ["Greywater Court", "Elm Terrace", "Riverside Flats", "Oak Gardens", "Linden House", "Park View"]
        for face, y in (("S", y0 + 3), ("N", y1 - 3 - 15)):
            self.building("apartment", x0 + 4, y, bw, 15, face, name=str(r.choice(names)), floors=int(r.integers(8, 14)))
            if x1 - x0 - bw > 40:
                self.building("apartment", x0 + bw + 14, y, (x1 - x0) - bw - 18, 15, face, name=str(r.choice(names)), floors=int(r.integers(7, 13)))
        self.paved.append({"kind": "parking", **rect(x0 + 4, y0 + 22, x1 - x0 - 8, 12)})
        cy0 = y0 + 36
        self.parks.append({"kind": "courtyard", **rect(x0 + 4, cy0, x1 - x0 - 8, max(4, (y1 - 19) - cy0 - 2))})

    def block_hospital(self, x0, y0, x1, y1):
        w, h = x1 - x0 - 16, 34
        self.building("hospital", x0 + 8, y1 - h - 2, w, h, "S", name="Greywater County Hospital", floors=4)
        self.paved.append({"kind": "parking", **rect(x0 + 4, y0 + 2, x1 - x0 - 8, (y1 - h - 2) - y0 - 12)})
        self.features.append({"kind": "dropoff", **rect(x0 + 8 + w // 2 - 10, y1 - h - 10, 20, 7)})

    def block_civic(self, x0, y0, x1, y1):
        self.building("police", x0 + 6, y1 - 24, 34, 22, "N", name="Greywater Police", floors=2)
        self.building("store", x0 + 50, y1 - 26, 38, 24, "N", name="Greywater Food Depot", floors=1)
        self.paved.append({"kind": "parking", **rect(x0 + 4, y0 + 2, x1 - x0 - 8, 22)})

    def block_school(self, x0, y0, x1, y1):
        self.building("school", x0 + 6, y0 + 2, 62, 26, "S", name="Greywater High", floors=2)
        self.fields.append({"kind": "sports", **rect(x0 + 8, y0 + 34, 56, (y1 - y0) - 38)})
        self.paved.append({"kind": "parking", **rect(x0 + 72, y0 + 2, (x1 - x0) - 76, 28)})

    def block_fire_gas(self, x0, y0, x1, y1):
        """South of Main St: fire station and gas station face Main; motel behind."""
        self.building("fire", x0 + 4, y1 - 22, 30, 20, "N", name="Greywater Fire Dept. Station 1", floors=2)
        g = self.building("gas", x0 + 44, y1 - 30, 14, 10, "N", name="Quik Fuel")
        self.features.append({"kind": "fuel_canopy", **rect(x0 + 40, y1 - 17, 22, 12)})
        self.paved.append({"kind": "forecourt", **rect(x0 + 38, y1 - 32, 26, 31)})
        self.building("motel", x0 + 4, y0 + 4, 52, 10, "N", name="Starlite Motel")
        self.paved.append({"kind": "parking", **rect(x0 + 4, y0 + 16, 52, 10)})
        self.features.append({"kind": "pylon", "text": "MOTEL", **rect(x0 + 60, y0 + 8, 1, 1)})
        self.features.append({"kind": "pylon", "text": "QUIK FUEL", **rect(x0 + 64, y1 - 4, 1, 1)})

    def block_park_church(self, x0, y0, x1, y1):
        self.building("church", x0 + 8, y0 + 4, 18, 28, "S", name="St. Mary's", floors=1, back_door=False)
        self.parks.append({"kind": "green", **rect(x0 + 32, y0 + 2, x1 - x0 - 34, y1 - y0 - 4)})
        for _ in range(40):
            self.trees.append([float(self.rng.uniform(x0 + 34, x1 - 2)), float(self.rng.uniform(y0 + 4, y1 - 4))])

    def block_park_sports(self, x0, y0, x1, y1):
        self.parks.append({"kind": "sports", **rect(x0, y0, x1 - x0, y1 - y0)})
        self.features.append({"kind": "diamond", **rect(x0 + 4, y0 + 4, 44, 44)})
        self.features.append({"kind": "courts", **rect(x0 + 54, y0 + 6, 32, 16)})
        self.features.append({"kind": "tennis", **rect(x0 + 54, y0 + 26, 34, 18)})
        self.building("restroom", x1 - 12, y0 + 30, 8, 6, "S", name="Park Restrooms", back_door=False)

    def block_park_pond(self, x0, y0, x1, y1):
        self.parks.append({"kind": "pond", **rect(x0, y0, x1 - x0, y1 - y0)})
        pw, ph = (x1 - x0) // 2, (y1 - y0) // 2
        self.ponds.append(rect(x0 + (x1 - x0 - pw) // 2, y0 + (y1 - y0 - ph) // 2, pw, ph))
        self.features.append({"kind": "gazebo", **rect(x0 + 10, y0 + 8, 6, 6)})
        for _ in range(50):
            tx, ty = self.rng.uniform(x0 + 2, x1 - 2), self.rng.uniform(y0 + 2, y1 - 2)
            p = self.ponds[-1]
            if not (p["x"] - 3 < tx < p["x"] + p["w"] + 3 and p["y"] - 3 < ty < p["y"] + p["h"] + 3):
                self.trees.append([float(tx), float(ty)])

    def farmland(self):
        r = self.rng
        x0 = RIVER[1] + 4
        top = HIGHWAY_Y - HALF["highway"] - 4
        for y in range(10, top - 40, 46):
            self.fields.append({"kind": str(r.choice(["corn", "wheat", "soy", "pasture"])), **rect(x0, y, COUNTY_X - HALF["county"] - 2 - x0, 40)})
            if not (BASE[1] - 50 < y < BASE[1] + BASE[3] + 10):
                self.fields.append({"kind": str(r.choice(["corn", "wheat", "pasture"])), **rect(COUNTY_X + HALF["county"] + 26, y, 70, 40)})
        fx = COUNTY_X + HALF["county"] + 6
        for y, name in ((54, "Hollis Farm"), (166, "Park Farm"), (262, "Lund Farm")):
            self.building("farmhouse", fx, y, 12, 10, "S", name=name, style="farm", floors=2)
            self.road("dirt", "x", y - 3, COUNTY_X + HALF["county"], fx + 14)
        self.building("barn", fx, 186, 14, 18, "S", name="Park Farm Barn", back_door=False)

    def to_dict(self):
        return {"w": W, "h": H, "seed": self.seed, "river": list(RIVER), "main_y": MAIN_Y, "highway_y": HIGHWAY_Y,
                "roads": self.roads, "bridges": self.bridges, "buildings": self.buildings, "lots": self.lots,
                "paved": self.paved, "parks": self.parks, "fields": self.fields, "trees": self.trees,
                "features": self.features, "ponds": self.ponds}


def rasterize(plan):
    """Grids for the simulation: wall, water, door (building id or -1), inside (building id or -1)."""
    wall = np.zeros((W, H), bool)
    water = np.zeros((W, H), bool)
    inside = np.full((W, H), -1, np.int32)
    door = np.full((W, H), -1, np.int32)
    window = np.full((W, H), -1, np.int32)                 # glass pane cells: wall until broken
    water[RIVER[0]:RIVER[1], :] = True
    for p in plan.get("ponds", []):
        water[p["x"]:p["x"] + p["w"], p["y"]:p["y"] + p["h"]] = True
    for br in plan["bridges"]:
        water[br["x"]:br["x"] + br["w"], br["y"]:br["y"] + br["h"]] = False
    for b in sorted(plan["buildings"], key=lambda b: b["kind"] != "compound"):    # compound first, buildings inside overwrite
        x, y, w, h = b["x"], b["y"], b["w"], b["h"]
        inside[x:x + w, y:y + h] = b["id"]
        wall[x:x + w, y] = wall[x:x + w, y + h - 1] = True
        wall[x, y:y + h] = wall[x + w - 1, y:y + h] = True
        for p in b["partitions"]:
            wall[min(p["x0"], p["x1"]):max(p["x0"], p["x1"]) + 1, min(p["y0"], p["y1"]):max(p["y0"], p["y1"]) + 1] = True
            for g in p["gaps"]:
                if p["y0"] == p["y1"]:
                    wall[g, p["y0"]] = False
                else:
                    wall[p["x0"], g] = False
        for d in b["doors"]:
            for dx in (0, 1) if b["kind"] not in ("house", "farmhouse", "bunker", "compound") else (0,):
                wall[d["x"] + dx, d["y"]] = False
                door[d["x"] + dx, d["y"]] = b["id"]
        for wx, wy in b.get("windows", []):
            window[wx, wy] = b["id"]
    plan["_window_grid"] = window
    return wall, water, inside, door


if __name__ == "__main__":
    import sys
    p = Plan(int(sys.argv[1]) if len(sys.argv) > 1 else 7).generate().to_dict()
    kinds, styles = {}, {}
    for b in p["buildings"]:
        kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
        if b["style"]:
            styles[b["style"]] = styles.get(b["style"], 0) + 1
    print(kinds)
    print(styles, "lots", len(p["lots"]), "roads", len(p["roads"]))
    wall, water, inside, door = rasterize(p)
    for b in p["buildings"]:                       # self-check: every front door is open
        for d in b["doors"]:
            assert not wall[d["x"], d["y"]], b
    assert all(0 <= b["x"] and b["x"] + b["w"] <= W and 0 <= b["y"] and b["y"] + b["h"] <= H for b in p["buildings"])
    print("ok", int(wall.sum()), "wall cells")
