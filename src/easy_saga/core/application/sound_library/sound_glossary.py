"""French words of sound-design file names, in English (the language CLAP and AudioSet understand).

Keys are lower case without accents ("cafe", "fenetre"); a key of several words ("machine a cafe") is matched before
its single words. A plural or a verb form has its own key when it is common in file names (portes, fermer, ferme).
Words that also exist in English but mean something else in a French file name are here too (course = run,
bureau = office). The user adds or replaces words with lines "word = english words" (Tools ▸ Sound analysis…).

`GENERIC_WORDS` are words of file and folder names that say nothing about the sound (bruitages, sfx, take, final…).
"""

import unicodedata

# fmt: off
BUILT_IN_GLOSSARY: dict[str, str] = {
    # Several words
    "machine a cafe": "coffee machine", "salle op": "operating room", "salle d operation": "operating room",
    "bloc operatoire": "operating room", "salle de bain": "bathroom", "salle a manger": "dining room",
    "salle de classe": "classroom", "salle d attente": "waiting room", "salle de reunion": "meeting room",
    "salle reunion": "meeting room", "salle etude": "study room", "salle de sport": "gym",
    "chambre froide": "cold room", "lave vaisselle": "dishwasher", "lave linge": "washing machine",
    "seche cheveux": "hair dryer", "grille pain": "toaster", "porte fenetre": "french window",
    "coup de feu": "gunshot", "coup de poing": "punch", "coup de pied": "kick", "coup de tonnerre": "thunderclap",
    "feu d artifice": "fireworks", "feux d artifice": "fireworks", "chasse d eau": "toilet flush",
    "bruit blanc": "white noise", "bruit de fond": "background noise", "pas de course": "running footsteps",
    "train arrive": "train arriving", "train depart": "train departing", "en dedans": "inside",
    "tic tac": "tick tock", "toc toc": "knock",
    # Ambiences and places
    "amb": "ambience", "ambiance": "ambience", "ambiances": "ambience", "atmos": "ambience",
    "appartement": "apartment", "maison": "house", "chambre": "bedroom", "cuisine": "kitchen", "salon": "living room",
    "couloir": "corridor", "escalier": "stairs", "escaliers": "stairs", "cave": "cellar", "grenier": "attic",
    "salle": "room", "piece": "room", "hall": "hall", "bureau": "office", "bureaux": "office", "hopital": "hospital",
    "clinique": "clinic", "ecole": "school", "classe": "classroom", "eglise": "church", "cathedrale": "cathedral",
    "gare": "train station", "quai": "platform", "aeroport": "airport", "port": "harbour",
    "marche": "walking", "marches": "steps",
    "magasin": "shop", "boutique": "shop", "supermarche": "supermarket", "restaurant": "restaurant", "bar": "bar",
    "cafeteria": "cafeteria", "usine": "factory", "atelier": "workshop", "chantier": "construction site",
    "parking": "car park", "rue": "street", "ville": "city", "village": "village", "campagne": "countryside",
    "foret": "forest", "bois": "wood", "jardin": "garden", "parc": "park", "plage": "beach", "mer": "sea",
    "ocean": "ocean", "riviere": "river", "fleuve": "river", "lac": "lake", "montagne": "mountain",
    "grotte": "cave", "desert": "desert", "champ": "field", "prison": "prison",
    "chateau": "castle", "tunnel": "tunnel", "metro": "subway", "foule": "crowd", "public": "audience",
    "interieur": "interior", "exterieur": "exterior", "int": "interior", "ext": "exterior", "nuit": "night",
    "jour": "day", "matin": "morning", "soir": "evening", "loin": "distant", "lointain": "distant",
    "proche": "close", "calme": "quiet", "silence": "silence",
    # Movement and the body
    "pas": "footsteps", "marcher": "walking", "course": "running", "courir": "running",
    "saut": "jump", "sauter": "jump", "chute": "fall", "tomber": "fall", "glissade": "slide", "glisser": "slide",
    "respiration": "breathing", "souffle": "breath", "soupir": "sigh", "cri": "scream", "cris": "screams",
    "hurlement": "howl", "rire": "laughter", "rires": "laughter", "pleurs": "crying", "pleurer": "crying",
    "toux": "cough", "tousser": "cough", "eternuement": "sneeze", "baiser": "kiss", "bisou": "kiss",
    "applaudissements": "applause", "voix": "voice", "voix off": "voice over", "chuchotement": "whisper",
    "murmure": "murmur", "parole": "speech", "dialogue": "dialogue", "battement": "heartbeat", "coeur": "heart",
    "auscultation": "stethoscope heartbeat", "estomac": "stomach", "manger": "eating", "boire": "drinking",
    "mastication": "chewing", "deglutition": "swallow", "vetements": "clothes", "habits": "clothes",
    "tissu": "cloth", "froissement": "rustle", "frottement": "rubbing", "mains": "hands", "main": "hand",
    "doigts": "fingers", "claquement": "snap", "gifle": "slap", "coup": "hit", "coups": "hits",
    "frapper": "hit", "bagarre": "fight", "combat": "fight",
    # Actions
    "ouvrir": "open", "ouvre": "open", "ouverture": "opening", "fermer": "close", "ferme": "closed",
    "fermeture": "closing", "fermee": "closed", "ouvert": "open", "ouverte": "open", "cassee": "broken",
    "brise": "broken", "brisee": "broken", "tombe": "fall", "tombee": "fall", "lance": "throw",
    "claquer": "slam", "claque": "slam", "toquer": "knock", "frappe": "knock",
    "casser": "break", "casse": "break", "bris": "shatter", "briser": "shatter", "eclat": "shatter",
    "tirer": "pull", "pousser": "push", "trainer": "drag", "rouler": "roll", "gratter": "scratch",
    "grattement": "scratch", "secouer": "shake", "verser": "pour", "remplir": "fill", "vider": "empty",
    "deposer": "put down", "poser": "put down", "prendre": "pick up", "ramasser": "pick up", "lancer": "throw",
    "jeter": "throw", "dechirer": "tear", "dechirure": "tear", "couper": "cut", "decouper": "cut",
    "taper": "type", "ecrire": "writing", "allumer": "switch on", "eteindre": "switch off", "demarrer": "start",
    "demarrage": "start", "arret": "stop", "arriver": "arriving", "arrive": "arriving", "arrivee": "arrival",
    "depart": "departure", "passage": "pass by", "passe": "pass by", "approche": "approach", "explosion": "explosion",
    "exploser": "explosion", "impact": "impact", "choc": "impact", "tir": "shot", "tirs": "shots",
    "grincement": "creak", "grincer": "creak", "grince": "creak", "craquement": "crack", "craquer": "crack",
    "crissement": "screech", "sifflement": "whistle", "siffler": "whistle", "bourdonnement": "buzz",
    "ronronnement": "purr", "vrombissement": "roar", "grondement": "rumble", "cliquetis": "rattle",
    "tintement": "jingle", "sonnerie": "ring", "sonner": "ring", "bip": "beep", "bips": "beeps", "clic": "click",
    "clics": "clicks", "goutte": "drip", "gouttes": "drips", "egouttement": "drip", "eclaboussure": "splash",
    "plouf": "splash", "bulles": "bubbles", "ecoulement": "flow",
    # Objects
    "porte": "door", "portes": "door", "portail": "gate", "fenetre": "window", "fenetres": "window",
    "volet": "shutter", "volets": "shutter", "rideau": "curtain", "tiroir": "drawer", "placard": "cupboard",
    "armoire": "wardrobe", "couvercle": "lid", "boite": "box", "carton": "cardboard", "sac": "bag",
    "valise": "suitcase", "cle": "key", "cles": "keys", "serrure": "lock", "verrou": "bolt", "poignee": "handle",
    "chaise": "chair", "table": "table", "lit": "bed", "canape": "sofa", "verre": "glass", "verres": "glasses",
    "bouteille": "bottle", "tasse": "cup", "assiette": "plate", "vaisselle": "dishes", "couverts": "cutlery",
    "couteau": "knife", "fourchette": "fork", "cuillere": "spoon", "casserole": "pan", "poele": "frying pan",
    "four": "oven", "frigo": "fridge", "refrigerateur": "fridge", "micro ondes": "microwave", "evier": "sink",
    "robinet": "tap", "douche": "shower", "baignoire": "bathtub", "toilettes": "toilet", "papier": "paper",
    "livre": "book", "page": "page", "pages": "pages", "stylo": "pen", "crayon": "pencil", "clavier": "keyboard",
    "souris": "mouse", "ordinateur": "computer", "telephone": "phone", "portable": "mobile phone",
    "television": "television", "radio": "radio", "horloge": "clock", "montre": "watch", "reveil": "alarm clock",
    "sonnette": "doorbell", "cloche": "bell", "cloches": "bells", "alarme": "alarm", "sirene": "siren",
    "machine": "machine", "moteur": "engine", "ventilateur": "fan", "climatisation": "air conditioning",
    "clim": "air conditioning", "chauffage": "heating", "aspirateur": "vacuum cleaner", "imprimante": "printer",
    "photocopieuse": "photocopier", "ascenseur": "lift", "escalator": "escalator", "interrupteur": "switch",
    "lampe": "lamp", "ampoule": "bulb", "neon": "neon light", "bougie": "candle", "allumette": "match",
    "briquet": "lighter", "cigarette": "cigarette", "pieces": "coins", "monnaie": "coins", "argent": "money",
    "caisse": "cash register", "outil": "tool", "outils": "tools", "marteau": "hammer", "scie": "saw",
    "perceuse": "drill", "tournevis": "screwdriver", "clou": "nail", "chaine": "chain", "chaines": "chains",
    "corde": "rope", "epee": "sword", "epees": "swords", "arme": "weapon", "pistolet": "pistol", "fusil": "rifle",
    "fleche": "arrow", "arc": "bow", "bouclier": "shield", "armure": "armour", "jouet": "toy", "ballon": "ball",
    "balle": "ball", "sifflet": "whistle", "tambour": "drum", "piano": "piano", "guitare": "guitar",
    "violon": "violin", "trompette": "trumpet", "musique": "music", "medical": "medical", "moniteur": "monitor",
    "stethoscope": "stethoscope", "seringue": "syringe", "brancard": "stretcher", "fauteuil roulant": "wheelchair",
    # Materials
    "metal": "metal", "metallique": "metal", "fer": "iron", "acier": "steel", "plastique": "plastic",
    "pierre": "stone", "cailloux": "pebbles", "gravier": "gravel", "sable": "sand", "terre": "earth",
    "boue": "mud", "herbe": "grass", "feuilles": "leaves", "feuille": "leaf", "branche": "branch",
    "branches": "branches", "beton": "concrete", "bitume": "asphalt", "carrelage": "tiles", "parquet": "wooden floor",
    "moquette": "carpet", "tapis": "rug", "cuir": "leather", "laine": "wool", "vitre": "window pane",
    "porcelaine": "porcelain", "ceramique": "ceramic", "eau": "water", "glace": "ice", "neige": "snow",
    "huile": "oil", "liquide": "liquid",
    # Nature and weather
    "pluie": "rain", "orage": "thunderstorm", "tonnerre": "thunder", "eclair": "lightning", "vent": "wind",
    "tempete": "storm", "grele": "hail", "brouillard": "fog", "vague": "wave", "vagues": "waves",
    "ressac": "surf", "cascade": "waterfall", "ruisseau": "stream", "source": "spring", "feu": "fire",
    "flammes": "flames", "braises": "embers", "crepitement": "crackle", "insectes": "insects", "insecte": "insect",
    "grillon": "cricket", "grillons": "crickets", "cigale": "cicada", "cigales": "cicadas", "abeille": "bee",
    "mouche": "fly", "moustique": "mosquito", "grenouille": "frog", "grenouilles": "frogs",
    # Animals
    "oiseau": "bird", "oiseaux": "birds", "chant": "song", "corbeau": "crow", "pigeon": "pigeon",
    "mouette": "seagull", "hibou": "owl", "chouette": "owl", "coq": "rooster", "poule": "hen", "poules": "hens",
    "canard": "duck", "chien": "dog", "chiens": "dogs", "aboiement": "bark", "aboiements": "barking",
    "chat": "cat", "chats": "cats", "miaulement": "meow", "cheval": "horse", "chevaux": "horses",
    "sabots": "hooves", "galop": "gallop", "vache": "cow", "vaches": "cows", "mouton": "sheep",
    "cochon": "pig", "chevre": "goat", "loup": "wolf", "loups": "wolves", "lion": "lion", "ours": "bear",
    "serpent": "snake", "rat": "rat", "chameau": "camel", "elephant": "elephant",
    "baleine": "whale", "dauphin": "dolphin", "singe": "monkey", "animal": "animal", "animaux": "animals",
    # Vehicles
    "voiture": "car", "voitures": "cars", "auto": "car", "camion": "truck", "bus": "bus", "moto": "motorbike",
    "velo": "bicycle", "train": "train", "trains": "trains", "tramway": "tram", "tram": "tram", "avion": "plane",
    "avions": "planes", "helicoptere": "helicopter", "bateau": "boat", "bateaux": "boats", "navire": "ship",
    "barque": "rowing boat", "voilier": "sailing boat", "klaxon": "horn", "frein": "brake", "freins": "brakes",
    "freinage": "braking", "pneus": "tyres", "circulation": "traffic", "trafic": "traffic", "charrette": "cart",
    "carrosse": "carriage", "char": "chariot",
    # Qualities
    "fort": "loud", "forte": "loud", "faible": "soft", "doux": "soft", "douce": "soft", "lent": "slow",
    "lente": "slow", "rapide": "fast", "grave": "low", "aigu": "high", "long": "long", "longue": "long",
    "court": "short", "courte": "short", "lourd": "heavy", "lourde": "heavy", "leger": "light", "legere": "light",
    "grand": "big", "grande": "big", "petit": "small", "petite": "small", "vieux": "old", "vieille": "old",
    "electrique": "electric", "mecanique": "mechanical", "humide": "wet", "mouille": "wet", "sec": "dry",
    "seche": "dry", "vide": "empty", "plein": "full", "boucle": "loop", "continu": "continuous",
}
# fmt: on

GENERIC_WORDS = frozenset(
    {
        "bruitage", "bruitages", "son", "sons", "sound", "sounds", "sfx", "fx", "effet", "effets", "effect",
        "effects", "divers", "misc", "various", "other", "autre", "autres", "audio", "track", "piste", "take",
        "prise", "version", "final", "finale", "new", "nouveau", "copy", "copie", "edit", "mix", "master",
        "stereo", "mono", "left", "right", "gauche", "droite", "test", "temp", "tmp", "untitled", "sans titre",
        "the", "and", "with", "les", "des", "une", "aux", "pour", "avec", "sur", "sous", "dans", "par", "great",
        "good", "bad", "exact", "need", "job", "nojob", "nofun", "fun", "starv", "relig", "library", "folder",
        "file", "fichier", "dossier", "export", "render", "bounce", "wav", "aif", "aiff", "mp3", "flac", "ogg",
    }
)  # fmt: skip


def fold_accents(text: str) -> str:
    """ "Fenêtre" → "Fenetre": file names are written with or without accents."""
    return "".join(
        character for character in unicodedata.normalize("NFD", text) if unicodedata.category(character) != "Mn"
    )


def parse_user_glossary(glossary_text: str) -> dict[str, str]:
    """The user's lines "word = english words" (blank lines and lines without "=" are ignored)."""
    user_glossary = {}
    for line in glossary_text.splitlines():
        word, separator, english_words = line.partition("=")
        if separator and word.strip() and english_words.strip():
            user_glossary[fold_accents(word.strip().lower())] = english_words.strip()
    return user_glossary
