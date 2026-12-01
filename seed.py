import sqlite3
import os
import sys
import hashlib
from datetime import datetime, timedelta
import random

# ── Config ────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database.db")
SCHEMA = os.path.join(BASE_DIR, "schema.sql")

COLLEGE_LAT = 10.7441  # NCERC Pampady
COLLEGE_LON = 76.4340
JCET_LAT = 10.7790     # JCET Lakkidi
JCET_LON = 76.4308

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

# ── 1. Routes Definition ──────────────────────────────────────────────────────
ROUTES_DATA = [
    {"id": 1, "bus_id": 1, "route_name": "Thiruvazhiyode Route", "region": "Palakkad"},
    {"id": 2, "bus_id": 2, "route_name": "Mattumontha Route", "region": "Palakkad"},
    {"id": 3, "bus_id": 3, "route_name": "Kollengode Route", "region": "Palakkad"},
    {"id": 4, "bus_id": 4, "route_name": "Kanjikode/Parali Route", "region": "Palakkad"},
    {"id": 5, "bus_id": 5, "route_name": "Nenmara Route", "region": "Palakkad"},
    {"id": 6, "bus_id": 6, "route_name": "Chittur/Kuzhalmannam Route", "region": "Palakkad"},
    {"id": 9, "bus_id": 9, "route_name": "Koppam/Vallapuzha Route", "region": "Palakkad"},
    {"id": 10, "bus_id": 10, "route_name": "Vadakkencherry Route", "region": "Thrissur"},
    {"id": 11, "bus_id": 11, "route_name": "Railway Colony Route", "region": "Palakkad"},
    {"id": 12, "bus_id": 12, "route_name": "Vandithavalam/Koduvayur Route", "region": "Palakkad"},
    {"id": 13, "bus_id": 13, "route_name": "Kumaramputhur Route", "region": "Palakkad"},
    {"id": 14, "bus_id": 14, "route_name": "Kunnamkulam Route", "region": "Thrissur"},
    {"id": 15, "bus_id": 15, "route_name": "Thrissur/Kuthiran Route", "region": "Thrissur"},
    {"id": 16, "bus_id": 16, "route_name": "Thrissur/Shornur Route", "region": "Thrissur"},
    {"id": 17, "bus_id": 17, "route_name": "Mudapallur/Vadakkencherry Route", "region": "Palakkad"},
    {"id": 18, "bus_id": 18, "route_name": "Pattambi Route", "region": "Palakkad"},
    {"id": 19, "bus_id": 19, "route_name": "Koppam/Pattambi Route", "region": "Palakkad"},
    {"id": 20, "bus_id": 20, "route_name": "Thrissur/Chelakkara Route", "region": "Thrissur"},
    {"id": 21, "bus_id": 21, "route_name": "Aryambavu Route", "region": "Palakkad"},
    {"id": 22, "bus_id": 22, "route_name": "Mannarkkad Route", "region": "Palakkad"},
    {"id": 23, "bus_id": 23, "route_name": "Mangalamkunnu Route", "region": "Palakkad"},
    {"id": 24, "bus_id": 24, "route_name": "Polpully/Kodumbu Route", "region": "Palakkad"},
    {"id": 25, "bus_id": 25, "route_name": "Kollengode/Nenmara Route", "region": "Palakkad"},
    {"id": 26, "bus_id": 26, "route_name": "Mundattikode/Wadakkanchery Route", "region": "Thrissur"},
    {"id": 27, "bus_id": 27, "route_name": "Perinthalmanna Route", "region": "Palakkad"},
    {"id": 31, "bus_id": 31, "route_name": "Kollengode/Pallassena Route", "region": "Palakkad"},
    {"id": 32, "bus_id": 32, "route_name": "MES/Mannarkkad Route", "region": "Palakkad"},
    {"id": 34, "bus_id": 34, "route_name": "Puthur Route", "region": "Palakkad"},
]

# Fill Placeholders
KNOWN_IDS = {r["id"] for r in ROUTES_DATA}
for i in range(1, 35):
    if i not in KNOWN_IDS:
        ROUTES_DATA.append({"id": i, "bus_id": i, "route_name": f"Route-{i} (Placeholder)", "region": "Palakkad"})
ROUTES_DATA.sort(key=lambda x: x["id"])

# ── 2. Stops (Direct Mapping) ─────────────────────────────────────────────────
STOPS_BY_ROUTE = {
# Route 1: Thiruvazhiyode → NCERC Pampady
    1: [
        {"name": "Thiruvazhiyode",     "lat": 10.894865544697517, "lon": 76.38864990132015, "order": 1},
        {"name": "Kulakkad",         "lat": 10.887445824461485, "lon":  76.37186933700029, "order": 2},
        {"name": "Mangode",        "lat": 10.886930470747826, "lon":  76.34855501550638, "order": 3},
        {"name": "Cherplasserry",      "lat": 10.880641733640433, "lon": 76.31707622064619, "order": 4},
        {"name": "Kuttikkode",          "lat": 10.863406879187657, "lon": 76.32687898344139, "order": 5},
        {"name": "Thrikkaderi",       "lat": 10.844698507613092, "lon": 76.34314785448193, "order": 6},
        {"name": "Kothakurissi",         "lat": 10.822813392459588, "lon": 76.35391829109672, "order": 7},
        {"name": "Varode",          "lat": 10.808188746257272, "lon":76.3792679431527, "order": 8},
        {"name": "Murukkumpatta",        "lat": 10.80204366327388, "lon":  76.40495652202729, "order": 9},
        {"name": "Nellikurissi",      "lat": 10.790853370884614, "lon": 76.4216352465794, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 2: Mattumontha → NCERC Pampady
    2: [
        {"name": "Mattumontha",            "lat": 10.795428548237048, "lon": 76.66384296895065, "order": 1},
        {"name": "Victoria College",          "lat": 10.783840505244706, "lon": 76.65241154194352, "order": 2},
        {"name": "Chunnambuthara", "lat": 10.784834128258002, "lon": 76.64512167879187, "order": 3},
        {"name": "Jainemedu",              "lat":10.78526913112484, "lon": 76.64449788305947, "order": 4},
        {"name": "Olavakkode",                      "lat": 10.797091338071223, "lon": 76.63912140078185, "order": 5},
        {"name": "Mankurussi",                    "lat": 10.792530385989071, "lon": 76.5187272935967, "order": 6},
        {"name": "Mankara",                    "lat": 10.786866669145235, "lon": 76.49696555281241, "order": 7},
        {"name": "Pathiripala",           "lat":10.78012483533415, "lon":76.47555951198854, "order": 8},
        {"name": "Pazhaya Lakkidi",          "lat": 10.776740596603219, "lon": 76.45142704627679, "order": 9},
        {"name": "Koottupaatha",        "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 3: Kollengode → NCERC Pampady → JCET Lakkidi
    3: [
        {"name": "Kollengode",            "lat": 10.61255855555371, "lon":  76.6973021975145, "order": 1},
        {"name": "Vadavannur",           "lat": 10.64165354858143, "lon":76.6917942871377, "order": 2},
        {"name": "Puthunagaram",        "lat": 10.681896897857445, "lon": 76.68730988914145, "order": 3},
        {"name": "Peruvambu",            "lat":10.698434939810666, "lon":76.6878949536836, "order": 4},
        {"name": "Kinassery",           "lat": 10.729529325791164, "lon":76.67091167396707, "order": 5},
        {"name": "Kazchaparambu",         "lat": 10.739882035132721, "lon":  76.64703265020785, "order": 6},
        {"name": "Kannanur",               "lat": 10.736779217484402, "lon":76.6163181488962, "order": 7},
        {"name": "Pallanchathanur",       "lat":10.741878076924388, "lon":76.59768801338903, "order": 8},
        {"name": "Peringottukurissi",       "lat": 10.756934754829485, "lon": 76.49364372003681, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon": 76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",     "lat": 10.778437736110941, "lon": 76.43105497789915, "order": 11},
    ],
# Route 4: Kanjikode/Parali → NCERC Pampady
    4: [
        {"name": "Kanjikode",         "lat":10.799317203679337, "lon":  76.75556036187002, "order": 1},
        {"name": "Pudussery",             "lat":10.792601860335761, "lon":76.72875102579242, "order": 2},
        {"name": "Chandranagar",            "lat": 10.772571412194585, "lon": 76.67797644619644, "order": 3},
        {"name": "Parli",                    "lat": 10.796014876299509, "lon":  76.56232786535898, "order": 4},
        {"name": "Thenur",                   "lat": 10.79704072002032, "lon": 76.53861821505379, "order": 5},
        {"name": "Mankurussi",                    "lat": 10.792530385989071, "lon": 76.5187272935967, "order": 6},
        {"name": "Mankara",                    "lat": 10.786866669145235, "lon": 76.49696555281241, "order": 7},
        {"name": "Pathiripala",           "lat":10.78012483533415, "lon":76.47555951198854, "order": 8},
        {"name": "Pazhaya Lakkidi",          "lat": 10.776740596603219, "lon": 76.45142704627679, "order": 9},
        {"name": "Koottupaatha",        "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon": 76.43408387864795, "order": 11},
    ],
# Route 5: Nenmara → NCERC Pampady → JCET Lakkidi
    5: [
        {"name": "Nenmara",           "lat": 10.593877675581533, "lon": 76.59971746476042, "order": 1},
        {"name": "NSS College",             "lat": 10.591044722983776, "lon":  76.57784704828894, "order": 2},
        {"name": "Chittilamcherry",           "lat":10.59895030103413, "lon": 76.55135401473775, "order": 3},
        {"name": "Thripallur",      "lat": 10.645231704804958, "lon": 76.56249233353019, "order": 4},
        {"name": "Alathur",        "lat": 10.645441682631255, "lon":  76.54596288509286, "order": 5},
        {"name": "Kavassery",       "lat": 10.657117833903994, "lon":  76.51922683929475, "order": 6},
        {"name": "Padur",          "lat": 10.65752999850528, "lon": 76.46339380240657, "order": 7},
        {"name": "Pazhambalakkode",         "lat": 10.682877565816899, "lon": 76.45878175233707, "order": 8},
        {"name": "Thiruvilwamala",            "lat": 10.730477823407464, "lon":  76.42739094624106, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",     "lat": 10.778437736110941, "lon": 76.43105497789915, "order": 11},
    ],
# Route 6: Chittur/Kuzhalmannam  → NCERC Pampady → JCET Lakkidi
    6: [
        {"name": "Chittur",              "lat": 10.700175827908792, "lon":  76.73920865251085, "order": 1},
        {"name": "Ambattupalayam",                "lat": 10.692297077158496, "lon": 76.72547168312201, "order": 2},
        {"name": "Tattamangalam",               "lat": 10.682867782424275, "lon": 76.70580705147246, "order": 3},
        {"name": "Koduvayur",                 "lat": 10.686970856254758, "lon":76.65942533255601, "order": 4},
        {"name": "Thenkurissi",                 "lat":10.700232251919012, "lon":  76.62950896731762, "order": 5},
        {"name": "Kuzhalmannam",                 "lat": 10.718682105153972, "lon": 76.60155382295288, "order": 6},
        {"name": "Chungamannam",                 "lat": 10.739079680959573, "lon": 76.57533685487691, "order": 7},
        {"name": "Kottayi",                         "lat":10.760041156660908, "lon": 76.54140143620535, "order": 8},
        {"name": "Peringottukurissi",          "lat": 10.756934754829485, "lon": 76.49364372003681, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":10.74392735282697, "lon": 76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",     "lat": 10.778437736110941, "lon":76.43105497789915, "order": 11},
    ],
# Route 9: Koppam → NCERC Pampady
    9: [
        {"name": "Koppam",                "lat": 10.865288146644758, "lon":  76.18745053542615, "order": 1},
        {"name": "Cherukod",                "lat":10.863998025955075, "lon": 76.23026982295677, "order": 2},
        {"name": "Vallapuzha",            "lat": 10.86427907989706, "lon":  76.23935910080259, "order": 3},
        {"name": "Ezhuvanthala",             "lat": 10.861533650431426, "lon": 76.25440796440998, "order": 4},
        {"name": "Nellaya",          "lat": 10.872967884393228, "lon":  76.2910751176378, "order": 5},
        {"name": "Thrikkaderi",             "lat": 10.844698507613092, "lon": 76.34314785448193, "order": 6},
        {"name": "Kadambur",                    "lat": 10.848304684624978, "lon": 76.40358365912604, "order": 7},
        {"name": "Ambalappara",                 "lat": 10.832746688669152, "lon":  76.41165370031153, "order": 8},
        {"name": "Murukkumpatta",                "lat": 10.80204366327388, "lon":  76.40495652202729, "order": 9},
        {"name": "Mangalam",               "lat":10.778441571017918, "lon":  76.43777059965912, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon": 76.43408387864795, "order": 11},
    ],
# Route 10: Vadakkencherry → NCERC Pampady
    10: [
        {"name": "Vadakkencherry",            "lat":10.599820414830948, "lon":  76.48833918760252, "order": 1},
        {"name": "Ayakkad",                    "lat": 10.605735775019964, "lon":  76.48021446299413, "order": 2},
        {"name": "Pullinkoottam",                     "lat": 10.610582378128727, "lon": 76.47437607148001, "order": 3},
        {"name": "Kannambra",                       "lat":10.617465555770305, "lon": 76.46103780445208, "order": 4},
        {"name": "Karappotta",                        "lat":10.621762462123549, "lon":  76.4438197975154, "order": 5},
        {"name": "Thachanadi",                   "lat": 10.633887875176681, "lon":  76.44993452980859, "order": 6},
        {"name": "Ayyappankunnu",                            "lat": 10.634433700093084, "lon": 76.45185172004182, "order": 7},
        {"name": "Plazhi",                      "lat": 10.663735138624956, "lon":  76.44714311130087, "order": 8},
        {"name": "Pazhayannur",                       "lat":10.685034824361866, "lon": 76.42268158248841, "order": 9},
        {"name": "Thiruvilwamala",                       "lat": 10.730477823407464, "lon":  76.42739094624106, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 11: Railway Colony → NCERC Pampady
    11: [
        {"name": "Railway Colony",            "lat":10.800761883785153, "lon": 76.63412044176356, "order": 1},
        {"name": "Muttikulangara",            "lat": 10.816195320231472, "lon": 76.60902345976079, "order": 2},
        {"name": "Poriyani",              "lat": 10.832056829805978, "lon":  76.58435890921675, "order": 3},
        {"name": "Mundur",                   "lat":10.836665913061468, "lon":  76.57994176310599, "order": 4},
        {"name": "Kongad",              "lat": 10.854090405234524, "lon": 76.52307009302277, "order": 5},
        {"name": "Keralassery",           "lat": 10.830415930925698, "lon": 76.4985470293875, "order": 6},
        {"name": "Mannur",                  "lat": 10.80198608459407, "lon":  76.47693359938962, "order": 7},
        {"name": "Pathiripala", "lat": 10.78012483533415, "lon": 76.47555951198854, "order": 8},
        {"name": "Pazhaya Lakkidi", "lat": 10.776740596603219, "lon": 76.45142704627679, "order": 9},
        {"name": "Koottupaatha", "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 12: Vandithavalam/Koduvayur  → NCERC Pampady → JCET Lakkidi
    12: [
        {"name": "Vandithavalam",             "lat": 10.658739534709051, "lon":  76.74359480964146, "order": 1},
        {"name": "pattenchery",                 "lat":10.663154859910835, "lon":  76.73338208741826, "order": 2},
        {"name": "Mettuvalavu",             "lat": 10.682334715816033, "lon": 76.70222854138093, "order": 3},
        {"name": "Koduvayur",             "lat": 10.686897678577516, "lon": 76.65919765694157, "order": 4},
        {"name": "Mahalikudam",                "lat": 10.712057666165485, "lon":  76.61088759121505, "order": 5},
        {"name": "Kuthanur",              "lat": 10.730423363691925, "lon": 76.54780498613911, "order": 6},
        {"name": "Maniayampara",                "lat": 10.740217486828534, "lon": 76.5131260500738, "order": 7},
        {"name": "Plapully",                     "lat":10.754680953713137, "lon":  76.50400076740371, "order": 8},
        {"name": "Peringottukurissi",                   "lat": 10.756934754829485, "lon": 76.49364372003681, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",     "lat": 10.778437736110941, "lon": 76.43105497789915, "order": 11},
    ],
# Route 13: Kumaramputhur → JCET Lakkidi → NCERC Pampady
    13: [
        {"name": "Kumaramputhur",     "lat":10.985020890057573, "lon": 76.42389520783793, "order": 1},
        {"name": "Mannarkkad",           "lat":10.993277719866501, "lon": 76.46097593874943, "order": 2},
        {"name": "Nellipuzha",              "lat": 10.993327334961915, "lon": 76.46916294024616, "order": 3},
        {"name": "Karimba",            "lat": 10.919962268188018, "lon": 76.52298347042837, "order": 4},
        {"name": "Kongad",              "lat": 10.854090405234524, "lon": 76.52307009302277, "order": 5},
        {"name": "Keralassery",           "lat": 10.830415930925698, "lon": 76.4985470293875, "order": 6},
        {"name": "Mannur",                  "lat": 10.80198608459407, "lon":  76.47693359938962, "order": 7},
        {"name": "Pathiripala", "lat": 10.78012483533415, "lon": 76.47555951198854, "order": 8},
        {"name": "Pazhaya Lakkidi", "lat": 10.776740596603219, "lon": 76.45142704627679, "order": 9},
        {"name": "Koottupaatha", "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi", "lat": 10.778437736110941, "lon": 76.43105497789915, "order": 11},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon":  76.43408387864795, "order": 12},
    ],
# Route 14: Kunnamkulam→ NCERC Pampady
    14: [
        {"name": "Kunnamkulam",           "lat": 10.650871534926011, "lon": 76.06968052786384, "order": 1},
        {"name": "Erumapetty",               "lat": 10.680342134647079, "lon": 76.15834436153722, "order": 2},
        {"name": "Ottupara",                  "lat": 10.665213162806234, "lon": 76.25202017088293, "order": 3},
        {"name": "Mullurkkara",               "lat":10.704421844886765, "lon": 76.27151029011638, "order": 4},
        {"name": "Shornur",              "lat": 10.767668768578806, "lon":  76.27644462194492, "order": 5},
        {"name": "Kulappully",            "lat": 10.781552529660617, "lon": 76.28044536015753, "order": 6},
        {"name": "Vaniyamkulam",            "lat":10.781977789311789, "lon": 76.32860184483347, "order": 7},
        {"name": "Manissery",               "lat": 10.777455842971099, "lon": 76.34412234117211, "order": 8},
        {"name": "Ottapalam",               "lat": 10.772912727905693, "lon":  76.37989182396298, "order": 9},
        {"name": "Koottupaatha",        "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon": 76.43408387864795, "order": 11},
    ],
# Route 15: Thrissur/Kuthiran → NCERC Pampady → JCET Lakkidi
    15: [
        {"name": "Thrissur",   "lat": 10.523373378616421, "lon":  76.21701505759503, "order": 1},
        {"name": "Mannuthy",      "lat": 10.535421754782869, "lon": 76.26440057188208, "order": 2},
        {"name": "Pattikkad",    "lat": 10.556400854244133, "lon":  76.32659569501993, "order": 3},
        {"name": "Kuthiran",       "lat":10.570905603562393, "lon":  76.37546151940779, "order": 4},
        {"name": "Vaniyampara",         "lat":10.578506288938762, "lon":  76.40941744406668, "order": 5},
        {"name": "Kallingal Padam",     "lat":10.590795384769617, "lon":76.41793867768975, "order": 6},
        {"name": "Elanad",                 "lat":10.627559881226226, "lon": 76.39450325699275, "order": 7},
        {"name": "Pazhayannur",     "lat":10.685034824361866, "lon": 76.42268158248841, "order": 8},
        {"name": "Thiruvilwamala",    "lat": 10.730477823407464, "lon":  76.42739094624106, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon":  76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",   "lat": 10.778437736110941, "lon": 76.43105497789915, "order": 11},
    ],
# Route 16: Thrissur/Shornur → JCET Lakkidi → NCERC Pampady
    16: [
        {"name": "Thrissur",            "lat":10.523265493099881, "lon":  76.21226944872392, "order": 1},
        {"name": "Kuranchery",           "lat":10.630612675468345, "lon":  76.22820550141863, "order": 2},
        {"name": "Ottupara",                  "lat": 10.665213162806234, "lon": 76.25202017088293, "order": 3},
        {"name": "Mullurkkara",               "lat":10.704421844886765, "lon": 76.27151029011638, "order": 4},
        {"name": "Shornur",              "lat": 10.767668768578806, "lon":  76.27644462194492, "order": 5},
        {"name": "Kulappully",            "lat": 10.781552529660617, "lon": 76.28044536015753, "order": 6},
        {"name": "Vaniyamkulam",            "lat":10.781977789311789, "lon": 76.32860184483347, "order": 7},
        {"name": "Manissery",               "lat": 10.777455842971099, "lon": 76.34412234117211, "order": 8},
        {"name": "Ottapalam",               "lat": 10.772912727905693, "lon":  76.37989182396298, "order": 9},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",  "lat": 10.778437736110941, "lon": 76.43105497789915,"order": 10},
        {"name": "Koottupaatha","lat": 10.774808283752087, "lon": 76.43160709013081, "order": 11},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 12},
    ],
# Route 17: Mudapallur/Vadakkencherry → NCERC Pampady → JCET Lakkidi
    17: [
        {"name": "Mudapallur",         "lat": 10.590012419899056, "lon": 76.5163525575795, "order": 1},
        {"name": "Vadakkencherry",            "lat": 10.600893313195131, "lon": 76.49007556224198, "order": 2},
        {"name": "Cheekode",            "lat": 10.616031397092641, "lon":  76.50379318773007, "order": 3},
        {"name": "Erattakulam",               "lat": 10.6363142807459, "lon":76.52146780505758, "order": 4},
        {"name": "Kavassery",            "lat": 10.657117833903994, "lon":  76.51922683929475, "order": 5},
        {"name": "Padur",                 "lat": 10.65752999850528, "lon": 76.46339380240657, "order": 6},
        {"name": "Plazhi",                      "lat": 10.663735138624956, "lon":  76.44714311130087, "order": 7},
        {"name": "Pazhayannur",                       "lat":10.685034824361866, "lon": 76.42268158248841, "order": 8},
        {"name": "Thiruvilwamala",                       "lat": 10.730477823407464, "lon":  76.42739094624106, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",   "lat":10.778437736110941, "lon": 76.43105497789915, "order": 11},
    ],
# Route 18: Pattambi → NCERC Pampady
    18: [
        {"name": "Pattambi",        "lat": 10.80572491854161, "lon": 76.19486639779375, "order": 1},
        {"name": "Ongallur",           "lat": 10.802759676967435, "lon":  76.21826076035364, "order": 2},
        {"name": "Pokkupadi",          "lat": 10.800667511011191, "lon": 76.23202691937523, "order": 3},
        {"name": "Vadanamkurissy",         "lat":10.791052066304479, "lon":  76.24553026078196, "order": 4},
        {"name": "Chuvanna Gate",     "lat":10.784720520502383, "lon": 76.26403689688314, "order": 5},
        {"name": "Kulappully",         "lat": 10.781552529660617, "lon": 76.28044536015753, "order": 6},
        {"name": "Vaniyamkulam",            "lat":10.781977789311789, "lon": 76.32860184483347, "order": 7},
        {"name": "Manissery",               "lat": 10.777455842971099, "lon": 76.34412234117211, "order": 8},
        {"name": "Ottapalam",               "lat": 10.772912727905693, "lon":  76.37989182396298, "order": 9},
        {"name": "Koottupaatha",            "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon": 76.43408387864795, "order": 11},
    ],
# Route 19: Koppam/Pattambi → NCERC Pampady
    19: [
        {"name": "Koppam",                "lat": 10.865288146644758, "lon":  76.18745053542615, "order": 1},
        {"name": "Amayur",                 "lat":10.838297062509191, "lon": 76.18876854402747, "order": 2},
        {"name": "Pattambi",                    "lat":10.806040132329246, "lon":  76.19228685571268, "order": 3},
        {"name": "Ongallur",                       "lat": 10.803185960223187, "lon":  76.21691565427761, "order": 4},
        {"name": "Pokkupadi",              "lat": 10.800667511011191, "lon": 76.23202691937523, "order": 5},
        {"name": "Vadanamkurissy",             "lat":10.791052066304479, "lon":  76.24553026078196, "order": 6},
        {"name": "Chuvanna Gate",              "lat":10.784720520502383, "lon": 76.26403689688314, "order": 7},
        {"name": "Kulappully",             "lat": 10.781552529660617, "lon": 76.28044536015753, "order": 8},
        {"name": "Vaniyamkulam",                "lat":10.781977789311789, "lon": 76.32860184483347, "order": 9},
        {"name": "Manissery",                 "lat": 10.777455842971099, "lon": 76.34412234117211, "order": 10},
        {"name": "Ottapalam",                        "lat": 10.772912727905693, "lon":  76.37989182396298, "order": 11},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon": 76.43408387864795, "order": 12},
    ],
# Route 20: Thrissur/Chelakkara→  NCERC Pampady
    20: [
        {"name": "Thrissur",            "lat": 10.526757820623446, "lon":  76.2123979749681, "order": 1},
        {"name": "Viyyur",                 "lat":10.553611936191903, "lon":  76.21555034504019, "order": 2},
        {"name": "Athani",                     "lat":10.616975673399658, "lon": 76.2141300832094, "order": 3},
        {"name": "Wadakkancherry",                 "lat": 10.664139101063451, "lon": 76.2484848193647, "order": 4},
        {"name": "Ottupara",                    "lat": 10.665213162806234, "lon": 76.25202017088293, "order": 5},
        {"name": "Vazhakkode",            "lat": 10.696536689660753, "lon": 76.27071000946447, "order": 6},
        {"name": "Panjal Road",                   "lat":10.708403992879841, "lon":  76.30658640284675, "order": 7},
        {"name": "Chelakkara",                    "lat": 10.69373302565392, "lon": 76.3424441242393, "order": 8},
        {"name": "Pazhayannur",      "lat": 10.685103995465738, "lon": 76.42165989447885, "order": 9},
        {"name": "Thiruvilwamala",              "lat": 10.730477823407464, "lon":  76.42739094624106, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":10.74392735282697, "lon": 76.43408387864795, "order": 11},
    ],
# Route 21: Aryambavu →  NCERC Pampady
    21: [
        {"name": "Aryambavu",           "lat":10.979266018645992, "lon": 76.40256042454129, "order": 1},
        {"name": "Kottappuram",               "lat":10.945512793318677, "lon": 76.40649454376225, "order": 2},
        {"name": "Thottara",                "lat": 10.935339048914615, "lon": 76.4154519454207, "order": 3},
        {"name": "Karimpuzha",       "lat": 10.918708440324272, "lon":76.41867041071914, "order": 4},
        {"name": "Thiruvazhiyode",          "lat": 10.894865544697517, "lon": 76.38864990132015, "order": 5},
        {"name": "Kalluvazhi",              "lat":10.869770212350069, "lon":  76.39139835939453, "order": 6},
        {"name": "Kadambur",                "lat":10.850518499752605, "lon": 76.40307718260999, "order": 7},
        {"name": "Ambalappara",              "lat": 10.832746688669152, "lon":  76.41165370031153, "order": 8},
        {"name": "Kanjirakadavu",          "lat": 10.780625097739408, "lon": 76.39423005622217, "order": 9},
        {"name": "Kayarampara",             "lat": 10.768334620693956, "lon": 76.40195049929615, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 22: Mannarkkad → NCERC Pampady
    22: [
        {"name": "Mannarkkad",                   "lat":10.993277719866501, "lon": 76.46097593874943, "order": 1},
        {"name": "Thachampara",                      "lat":10.957008719417393, "lon":  76.5086288667485, "order": 2},
        {"name": "Edakurissi",        "lat":10.930449496502641, "lon": 76.527363419015, "order": 3},
        {"name": "Karimba",               "lat": 10.919962268188018, "lon": 76.52298347042837, "order": 4},
        {"name": "Kalladikode",           "lat": 10.896410796851564, "lon":  76.53699179362538, "order": 5},
        {"name": "Kongad",                "lat": 10.854090405234524, "lon": 76.52307009302277, "order": 6},
        {"name": "Keralassery",             "lat": 10.830415930925698, "lon": 76.4985470293875, "order": 7},
        {"name": "Mannur",            "lat": 10.80198608459407, "lon":  76.47693359938962, "order": 8},
        {"name": "Pathiripala",           "lat": 10.78012483533415, "lon": 76.47555951198854, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon": 76.43408387864795, "order": 10},
    ],
# Route 23: Mangalamkunnu → NCERC Pampady
    23: [
        {"name": "Mangalamkunnu",            "lat":10.888521436249206, "lon":  76.40146946310048, "order": 1},
        {"name": "Punchapadam",               "lat": 10.879177248293589, "lon": 76.42587406305324, "order": 2},
        {"name": "Kadampazhipuram",       "lat": 10.873469152321318, "lon": 76.44930934245338, "order": 3},
        {"name": "Azhiyannur",         "lat": 10.870499498318594, "lon":  76.46761991197302, "order": 4},
        {"name": "Peringode",            "lat":10.865664633018639, "lon": 76.48252873656345, "order": 5},
        {"name": "Kongad",                "lat": 10.854090405234524, "lon": 76.52307009302277, "order": 6},
        {"name": "Keralassery",             "lat": 10.830415930925698, "lon": 76.4985470293875, "order": 7},
        {"name": "Mannur",            "lat": 10.80198608459407, "lon":  76.47693359938962, "order": 8},
        {"name": "Pathiripala",           "lat": 10.78012483533415, "lon": 76.47555951198854, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 10},
    ],
# Route 24: Polpully/Kodumbu → NCERC Pampady
    24: [
        {"name": "Polpully",              "lat":10.728983774755177, "lon": 76.73322086107056, "order": 1},
        {"name": "Kodumbu",               "lat":10.74170176503985, "lon": 76.69737668424828, "order": 2},
        {"name": "Palakkad",         "lat": 10.773375059213661, "lon": 76.65700295386713, "order": 3},
        {"name": "Melamuri",      "lat":10.771377603793248, "lon": 76.63754245161759, "order": 4},
        {"name": "Pudur",              "lat": 10.769026292887135, "lon": 76.62254197465002, "order": 5},
        {"name": "Odanur",                 "lat":10.785961575276199, "lon":  76.55442556926725, "order": 6},
        {"name": "Parli",                       "lat": 10.796014876299509, "lon":  76.56232786535898, "order": 7},
        {"name": "Mankara",                    "lat": 10.786866669145235, "lon": 76.49696555281241, "order": 8},
        {"name": "Pathiripala",             "lat": 10.78012483533415, "lon": 76.475559511988543, "order": 9},
        {"name": "Koottupaatha",             "lat": 10.774808283752087, "lon": 76.43160709013081, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 25: Kollengode → NCERC Pampady
    25: [
        {"name": "Kollengode",           "lat": 10.612774320410546, "lon":  76.69787430255623, "order": 1},
        {"name": "Vithanassery",          "lat":10.601940564678161, "lon": 76.61605225276381, "order": 2},
        {"name": "Nenmara",              "lat": 10.593877675581533, "lon": 76.59971746476042, "order": 3},
        {"name": "Thrippalur",       "lat": 10.645231704804958, "lon": 76.56249233353019, "order": 4},
        {"name": "Alathur",          "lat": 10.645441682631255, "lon":  76.54596288509286, "order": 5},
        {"name": "Kavassery",        "lat": 10.657117833903994, "lon":  76.51922683929475, "order": 6},
        {"name": "Athipotta",               "lat": 10.664347310340675, "lon": 76.48756394326273, "order": 7},
        {"name": "Pazhambalacode",                     "lat": 10.682877565816899, "lon": 76.45878175233707, "order": 8},
        {"name": "Thiruvilwamala",             "lat": 10.730477823407464, "lon":  76.42739094624106, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat": 10.74392735282697, "lon": 76.43408387864795, "order": 10},
    ],
# Route 26: Mundattikode/Wadakkanchery→ NCERC Pampady → JCET Lakkidi
    26: [
        {"name": "Mundattikode",              "lat":10.6438098246162, "lon": 76.18984219956305, "order": 1},
        {"name": "Aryampadam",             "lat":10.64208567942686, "lon":  76.20532338744785, "order": 2},
        {"name": "Wadakkancherry",                 "lat": 10.664139101063451, "lon": 76.2484848193647, "order": 3},
        {"name": "Ottupara",                    "lat": 10.665213162806234, "lon": 76.25202017088293, "order": 4},
        {"name": "Vazhakkode",            "lat": 10.696536689660753, "lon": 76.27071000946447, "order": 5},
        {"name": "Panjal Road",                   "lat":10.708403992879841, "lon":  76.30658640284675, "order": 6},
        {"name": "Chelakkara",                    "lat": 10.69373302565392, "lon": 76.3424441242393, "order": 7},
        {"name": "Chelakkod",                "lat":10.689522673337093, "lon":  76.37610613086261, "order": 8},
        {"name": "Pazhayannur",      "lat": 10.685103995465738, "lon": 76.42165989447885, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",     "lat": 10.778437736110941, "lon":76.43105497789915, "order": 11},
    ],
# Route 27: Perinthalmanna → NCERC Pampady
    27: [
        {"name": "Perinthalmanna",                 "lat":10.97542943244083, "lon": 76.22546505295091, "order": 1},
        {"name": "Paral",                      "lat":10.927857791288286, "lon":76.27587636734177, "order": 2},
        {"name": "karalmanna",                   "lat":10.89514561647176, "lon":76.31232832768801, "order": 3},
        {"name": "Cherplassery",               "lat":10.879740554637072, "lon":76.31584007146571, "order": 4},
        {"name": "Thrikkaderi",                    "lat":10.851313464988634, "lon":76.34327985576863, "order": 5},
        {"name": "Kothakurussi",                 "lat": 10.823068862308341, "lon":  76.35366406616401, "order": 6},
        {"name": "Thottakkara",              "lat": 10.784701919910638, "lon":  76.37404072416282, "order": 7},
        {"name": "ottapalam",         "lat":10.776572079933507, "lon": 76.37603000115756, "order": 8},
        {"name": "Kayarampara",    "lat":10.767972201160733, "lon":76.40229916494397, "order": 9},
        {"name": "Palappuram kavu",            "lat": 10.769846918019088, "lon": 76.41771122734293, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 11},
    ],
# Route 31: Kollengode/Pallassena → NCERC Pampady → JCET Lakkidi
    31: [
        {"name": "Kollengode",       "lat": 10.613244243931296, "lon": 76.69220015036593, "order": 1},
        {"name": "Pallassena",                    "lat": 10.624306561641587, "lon": 76.66263929038556, "order": 2},
        {"name": "Thalur",                    "lat": 10.626851038295575, "lon":  76.63247000283124, "order": 3},
        {"name": "Pallavur",                        "lat": 10.630296275492903, "lon": 76.61891816686231, "order": 4},
        {"name": "Kunissery",                     "lat":10.636298063873507, "lon": 76.5931842054157, "order": 5},
        {"name": "Alathur",                     "lat": 10.645441682631255, "lon":  76.54596288509286, "order": 6},
        {"name": "Kavassery",                "lat": 10.657117833903994, "lon":  76.51922683929475, "order": 7},
        {"name": "Padur",                  "lat": 10.659267944045869, "lon":  76.46159617270983, "order": 8},
        {"name": "Pazhayannur",       "lat": 10.686680065959537, "lon":76.42267337090331, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon":  76.43408387864795, "order": 10},
        {"name": "Jawaharalal College of Engineering & Technology(JCET), Lakkidi",     "lat": 10.778437736110941, "lon": 76.43105497789915, "order": 11},
    ],
# Route 32: MES/Mannarkkad → NCERC Pampady
    32: [
        {"name": "MES College",              "lat":10.989593764999478, "lon": 76.43818218185712, "order": 1},
        {"name": "Kunthipuzha",               "lat":10.990627606393362, "lon":76.44449681959522, "order": 2},
        {"name": "Kodathipadi",             "lat": 10.988940276864154, "lon":  76.45133992381814, "order": 3},
        {"name": "Mannarkkad",          "lat": 10.993253352669537, "lon": 76.46088114685598, "order": 4},
        {"name": "Kottassery",          "lat": 10.861815832003462, "lon": 76.5022610759135, "order": 5},
        {"name": "Kongad",              "lat": 10.854090405234524, "lon": 76.52307009302277, "order": 6},
        {"name": "Keralassery",           "lat": 10.830415930925698, "lon": 76.4985470293875, "order": 7},
        {"name": "Mannur",                  "lat": 10.80198608459407, "lon":  76.47693359938962, "order": 8},
        {"name": "Pathiripala", "lat": 10.78012483533415, "lon": 76.47555951198854, "order": 9},
        {"name": "Pazhaya Lakkidi", "lat": 10.776740596603219, "lon": 76.45142704627679, "order": 10},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":10.74392735282697, "lon": 76.43408387864795, "order": 11},
    ],
# Route 34: Puthur → NCERC Pampady
    34: [
        {"name": "Puthur",                 "lat": 10.790526891270753, "lon": 76.66087253951208, "order": 1},
        {"name": "Victoriya College",      "lat": 10.78403134062602, "lon": 76.65268236749014, "order": 2},
        {"name": "Mepparambu",           "lat": 10.774978963504417, "lon":  76.63140954051102, "order": 3},
        {"name": "Parli",                    "lat": 10.796014876299509, "lon":  76.56232786535898, "order": 4},
        {"name": "Thenur",                   "lat": 10.79704072002032, "lon": 76.53861821505379, "order": 5},
        {"name": "Mankurussi",                    "lat": 10.792530385989071, "lon": 76.5187272935967, "order": 6},
        {"name": "Mankara",                    "lat": 10.786866669145235, "lon": 76.49696555281241, "order": 7},
        {"name": "Pathiripala",           "lat":10.78012483533415, "lon":76.47555951198854, "order": 8},
        {"name": "Pazhaya Lakkidi",          "lat": 10.776740596603219, "lon": 76.45142704627679, "order": 9},
        {"name": "Nehru College of Engineering & Research Centre(NCERC), Pampady",     "lat":  10.74392735282697, "lon": 76.43408387864795, "order": 10},
    ],
}


# ── 3. Generators ─────────────────────────────────────────────────────────────
FIRST_NAMES = ["Rahul", "Sneha", "Arjun", "Anjali", "Midhun", "Kavya", "Vishnu", "Pooja", "Jithin", "Reshma"]
LAST_NAMES = ["K", "Nair", "Menon", "Pillai", "Das", "V", "S", "Kumar"]

def make_drivers():
    drivers = []
    for i in range(1, 35):
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        drivers.append({
            "code": f"D{i:03d}",
            "name": name,
            "phone": f"9{random.randint(100000000, 999999999)}",
            "bus_id": i
        })
    return drivers

def make_students(stop_id_map, stops_dict):
    students = []
    code_counter = 1
    for route_id, stops in stops_dict.items():
        for s in stops:
            # Only add students to pickup points, not college destinations
            if any(name in s["name"].lower() for name in ["ncerc", "jcet", "nehru", "jawaharalal"]):
                continue
            
            key = (route_id, s["order"])
            if key in stop_id_map:
                count = random.randint(3, 6)
                for _ in range(count):
                    fn = random.choice(FIRST_NAMES)
                    ln = random.choice(LAST_NAMES)
                    students.append({
                        "code": f"S{code_counter:03d}",
                        "name": f"{fn} {ln}",
                        "bus_id": route_id,
                        "stop_id": stop_id_map[key]
                    })
                    code_counter += 1
    return students

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    reset = "--reset" in sys.argv
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print("[OK] Reset Database")

    conn = sqlite3.connect(DB_PATH)
    with open(SCHEMA, encoding="utf-8") as f:
        conn.executescript(f.read())
    cur = conn.cursor()

    # Insert 34 Buses
    for i in range(1, 35):
        cur.execute("INSERT INTO buses (id, bus_number, capacity) VALUES (?,?,?)", 
                    (i, f"KL-09-B{i:03d}", 55))

    # Insert 34 Routes
    for r in ROUTES_DATA:
        cur.execute("INSERT INTO routes (id, bus_id, route_name, region) VALUES (?,?,?,?)",
                    (r["id"], r["bus_id"], r["route_name"], r["region"]))

    # Insert Specified Stops
    STOPS_BY_ROUTE_INT = {int(k): v for k, v in STOPS_BY_ROUTE.items()}
    for route_id, stops in STOPS_BY_ROUTE_INT.items():
        for s in stops:
            cur.execute("""
                INSERT INTO route_stops (route_id, stop_name, latitude, longitude, stop_order)
                VALUES (?,?,?,?,?)
            """, (route_id, s["name"], s["lat"], s["lon"], s["order"]))

    conn.commit()

    # Map stop IDs for student assignment
    stop_rows = cur.execute("SELECT id, route_id, stop_order FROM route_stops").fetchall()
    stop_id_map = {(row[1], row[2]): row[0] for row in stop_rows}

    # Insert Drivers
    for d in make_drivers():
        cur.execute("""
            INSERT INTO drivers (driver_code, full_name, phone, bus_id, password_hash)
            VALUES (?,?,?,?,?)
        """, (d["code"], d["name"], d["phone"], d["bus_id"], hash_password("password123")))

    # Insert Students (3-6 per stop)
    students = make_students(stop_id_map, STOPS_BY_ROUTE_INT)
    for s in students:
        cur.execute("""
            INSERT INTO students (student_code, full_name, bus_id, stop_id, password_hash)
            VALUES (?,?,?,?,?)
        """, (s["code"], s["name"], s["bus_id"], s["stop_id"], hash_password("password123")))

    conn.commit()
    print(f"[OK] Database Ready: 34 Buses/Routes, {len(students)} Students.")
    conn.close()

if __name__ == "__main__":
    main()