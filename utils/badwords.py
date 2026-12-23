"""Static word lists for the profanity / scam filter.

Edit freely. Runtime additions/removals done with the `profanity` commands are
stored in data.json and do NOT need changes here.
"""

# ─── PHISHING / SCAM DOMAINS (matched only inside links) ───
PHISHING_DOMAINS = [
    "grabify", "iplogger", "screenshotter", "blasze", "ps3cfw",
    "api.grabify", "yoink", "leakinfo", "steamgift", "steam-gift",
    "gift-steam", "csgo-skin", "ssteam", "steamcommunity.ru",
    "steamcommunitv", "steampowered.ru", "free-robux", "robuxgenerator",
    "robloxgenerator", "vbucksgenerator", "fortnite-free",
    "freeskins", "skindex", "epicgames.gift",
    "twitch.gift", "giftcardcodes", "gift-card-generator",
    "paypal.gift", "paypa1", "paypai", "amazon.gift", "amaz0n",
    "linkvertise", "bc.vc", "shrink.pe", "exe.io", "za.gl",
    "fc.lc", "gplinks", "clk.sh", "short.pe", "ouo.io",
    "clicksfly", "shrinkearn", "payskip", "skip.ads",
    "hackforums", "nulled.to", "cracked.io", "exploit.in",
]

# ─── BAD WORDS ───
BAD_WORDS = [
    # Hindi
    "mc", "bc", "bsdk", "gandu", "chutiya", "lavda", "maderchod", "behenchod",
    "loda", "gaand", "randi", "madarchod", "bhenchod", "bhosdi", "harami",
    "haramzada", "chut", "bhosdike", "lund",
    "teri maa", "teri bhen", "teri ma", "teri bhan",
    "tere baap", "chodu", "chod", "chudai", "chuday", "bhosda", "bhosdiwale",
    "gand", "gandiya", "lauda", "laudu", "lawda", "lawdu",
    "maa ki aankh", "maa ka", "bhen ke", "maa ke", "bhen ka",
    "raand", "raaand", "randwa", "raandi",
    "hijra", "hijda", "kutiya", "kutti", "kamina",
    "kamini", "dalla", "dallay", "bhad mein ja", "bhad me ja",
    "jhaat", "jhaatu", "jhatu", "tatti", "tattu",
    "chutad", "laude", "laudey", "ghanta", "ghante",
    "maa chod", "baap chod", "behen chod",
    "teri gaand", "teri chut", "tera lund", "teri randi",
    "ullu ka pattha", "saala", "saali", "sale", "sali",
    "randichod", "gaandmara",
    "chutmarke", "lundbaaz", "chutbaaz", "gandbaaz", "chutpanti",
    "bhosadike", "maa chudao", "randike", "chodd", "choodu",
    # user-added
    "lodu", "land", "condom", "madarchsd",
    "beti chod", "lund le", "teri ma ki chut",
    "tmc", "bkl", "l@nd", "g@ndu", "bur",
    # leet / symbol variants
    "chutya", "chutiaa", "chutiah", "chu7iya", "chu+iya", "ch00tiya", "chut1ya",
    "bhainchod", "bhaanchod", "bh@inchod",
    "madarchaud", "m@d@rchod",
    "gaandu", "ganduu", "gandoo", "g@@ndu",
    "haramkhor", "h@r@mkhor",
    "tharki", "tharkey", "tharkee", "th@rki",
    "ranndi", "r@ndi",
    "saalon", "s@@l@",
    "bakchod", "bakchodi", "b@kchod",
    "looda", "lu0da",
    "saand", "s@@nd",
    "gawaar", "ganwar", "g@w@ar",
    "bewakoof", "be-wakoof", "b3w@k00f",
    "badmash", "b@dm@sh",
    "thug", "chor", "chhor", "ch0r",
    "jhaant", "jh@@nt",
    "nikamma", "n1k@mm@", "k@min@",
    "neeach", "neech", "n33ch",
    "upari", "upr@", "galat", "g@l@t", "bekaar", "b3k@r",
    # English
    "fuck", "shit", "bitch", "asshole", "motherfucker", "bastard",
    "dick", "pussy", "cunt", "slut", "whore", "nigger", "nigga",
    "faggot", "fucker", "fuckoff", "fuckup", "fuckwit",
    "cock", "boobs", "tits", "penis",
    "vagina", "anal", "anus", "piss", "wanker", "tosser",
    "twat", "bellend", "prick", "knob", "wank",
    "fucking", "bullshit", "ass", "idiot", "stupid",
    "chink", "spic", "kike", "fag", "tranny", "dyke",
    "kill", "murder", "suicide", "rape", "pedo", "terrorist",
    "porn", "xxx", "sex", "blowjob", "handjob", "nude", "nudes",
    # batch 2 Hindi
    "bahenchod", "betichod", "chutia", "haraami",
    # batch 3 Hindi / Hinglish
    "bhosdiwala", "bhosadiwala", "bhosdiwali", "bhonsdike", "bhosadi", "bhosadika",
    "madrchod", "madharchod", "mdrchd", "mdchd", "mderchod", "maderchood",
    "bhenchood", "behnchod", "behanchod", "bhnchod", "bhencho", "behno ke",
    "chutiye", "chutiyapa", "chutiyapanti", "chutiyo", "chootiya", "chutiyagiri",
    "gandmasti", "gaandmasti", "gandfat", "gaandfat", "gandfaad",
    "gaandfaad", "gandphat", "gandmar", "gaandmar", "gandmarau", "gaymaster",
    "lundfakir", "lundtopi", "lauda lehsun", "lund choos", "lund chus", "lauda le",
    "choos le", "chus le", "chusa", "chuslo", "chusna",
    "randi ka", "randi ke", "randi baaz", "randibaaz", "randikhana", "randi rona",
    "rakhail", "rakhel", "chinaal", "chinal", "besharam", "beghairat", "kutte",
    "kutta", "kutte ki aulad", "kamine", "kaminey", "kamino", "haramkhoro",
    "haramzade", "haramzadi", "haramzado", "najayaz", "nalayak",
    "suar", "suvar", "sooar", "suar ke", "suar ki aulad", "janwar ki aulad",
    "teri maa ki", "teri behen ki", "teri behan ki", "teri behen ka", "teri ammi",
    "teri behen ko", "teri maa ko", "maa ki chut", "behen ki chut", "behan ki chut",
    "maa ka bhosda", "behen ka bhosda", "maa chuda", "behen chuda", "bahen chod",
    "baap ki", "baap ka", "tere baap ki", "tere baap ka", "teri aukat",
    "chudwa", "chudwale", "chudwana", "chudwaya", "chudai kar", "chudail",
    "gaandu insan", "tatte", "tatti kha", "tatte chat", "chat le", "chaat le",
    "muth", "mutth", "muthal", "muthmar", "hilana", "hilaana",
    "jhant", "jhantu", "jhaant ka", "jhaat ka bal",
    "bakland", "baklol", "bewda", "nashedi", "gawar", "ghatiya", "gandagi",
    "ullu ke pathe", "ullu ka patha", "pagal aurat", "dogla", "doglapan",
    "napunsak", "hijade", "hijado", "chakka", "chhakka",
    "mkc", "mkb", "bhkl", "bsdki", "bsdke", "bhsdk", "chutiy@", "g@nd", "l@vda",
    "l@wda", "bh0sdi", "ch0d", "g@@nd", "m@dherchod",
    # batch 3 English
    "fuk", "fuq", "fck", "fcuk", "phuck", "fuckyou", "fuck you", "fuck off",
    "fucked", "fucks", "fucka", "mofo", "motherfucking", "mother fucker",
    "bitches", "biatch", "btch", "b1tch", "bastards", "dumbass", "jackass", "asshat",
    "assholes", "arsehole", "arse", "dipshit", "bullcrap", "crap", "shithead",
    "shitty", "shitface", "piss off", "pissed", "cocksucker", "cock sucker",
    "dickhead", "dickface", "dicks", "cunts", "slutty", "whores", "hoe", "thot",
    "nutsack", "ballsack", "jerkoff", "jerk off", "cum", "cumming", "cumshot",
    "blowjobs", "deepthroat", "milf", "hentai", "boobies", "titties", "nipples",
    "retard", "retarded", "spastic", "nigg", "niggas", "niggers", "negro",
    "rapist", "molest", "incest", "bestiality", "child porn", "cp porn",
    "kys", "kill yourself", "go die", "suck my", "screw you", "stfu", "gtfo", "wtf",
]

# Words/phrases that are ALWAYS allowed (all servers)
GOOD_WORDS = [
    "hy", "helo", "hello", "hmmm", "hmmmm",
    "free user pass", "free key", "free silent aim cover key",
]

# Single tokens that are never flagged, whatever the normalisation does
SAFE_WORDS = frozenset({
    "bro", "hello", "helo", "hi", "hey", "ok", "okay",
    "yes", "no", "lol", "lmao", "bye", "sup", "yo",
    "hmm", "hm", "ah", "oh", "uh", "um", "bruh",
    "haha", "hehe", "nice", "good", "bad", "wow",
    "am",  # Turkish word also caught here; word stays in BAD_WORDS but never flagged alone
    "thanks", "thx", "ty", "np", "gg", "gz",
    "hy", "hmmm", "hmmmm",
})

# ─── MASS WORD PACK (45 groups, added by owner request) ───
# Multi-language profanity pack: Hindi phrases/core/slang, English, Arabic,
# Urdu, Punjabi, Marathi, Bengali, Tamil, Telugu, Malayalam, Kannada, Gujarati,
# Odia, Nepali, Persian, Turkish, Russian, Spanish, French, German, Italian,
# Portuguese, Dutch, Swedish, Polish, Greek, Thai, Vietnamese, Indonesian,
# Tagalog, Swahili, Japanese, Korean, Chinese, abbreviations, leet, compounds.
MASS_WORD_GROUPS = {
    "hindi_full_phrases": ["ma ki", "maa ki", "maki", "maaki", "teri ma ki", "teri maa ki", "terimaki", "terimaaki", "bhen ki", "behen ki", "bhenki", "behenki", "teri bhen ki", "teri behen ki", "maa ka", "ma ka", "bhen ka", "behen ka", "maa chud", "ma chud", "bhen chud", "behen chud", "maa ka bhosda", "ma ka bhosda", "bhen ka bhosda", "maa ka lund", "ma ka lund", "bhen ka lund", "maa ka lauda", "ma ka lauda", "bhen ka lauda", "maa ki chut", "ma ki chut", "bhen ki chut", "maa ki gand", "ma ki gand", "bhen ki gand", "teri ma ka", "teri maa ka", "teri bhen ka", "teri ma ka bhosda", "teri maa ka bhosda", "teri bhen ka bhosda", "teri behen ka bhosda", "ma chod", "maa chod", "machod", "maachod", "bhen chod", "behen chod", "benchod", "behenchod", "behen ki chut", "bhenkichut", "maakichut", "maki chut", "teri ma ki chut", "teri maakichut", "maa ka loda", "ma ka loda", "bhen ka loda", "maa ka gand", "ma ka gand", "bhen ka gand", "maa ka chut", "ma ka chut", "bhen ka chut", "maa ki gand mar", "ma ki gand mar", "bhen ki gand mar", "behen ki gand mar", "maa ki chut mar", "ma ki chut mar", "bhen ki chut mar", "behen ki chut mar"],
    "hindi_core": ["bhosdi", "bhosdike", "bhosdiwala", "bhosdika", "bhosdiki", "bhosdiyo", "bhosda", "bhosari", "bhosar", "bhosri", "bhosra", "bhosd", "bhenchod", "benchod", "bhencho", "bencho", "bhenchodi", "benchodi", "bhenchoda", "bench", "madarchod", "maderchod", "madrchod", "madarchoad", "maderchoad", "chutiya", "chutia", "chutiye", "chutyia", "chutiyapa", "chutiyagiri", "gandu", "gaand", "gaandu", "gndu", "gandwa", "gand", "lund", "lauda", "loda", "lound", "lundwa", "bhadwa", "bhadva", "bhadwe", "bhadwo", "harami", "haramii", "haramzada", "haramkhor", "haramzaadi", "kamina", "kameena", "kamini", "kamino", "kaminey", "randi", "randwa", "randwe", "randika", "kutti", "kutiya", "kutta", "kutte", "kuttya", "suar", "suwar", "suarwa", "bhak", "bhaak", "bhakwaas", "bhakkas", "matherchod", "motherchod", "matherchoad", "motherchoad", "mkc", "bkc", "mc", "bc", "bsdk", "bhsdk", "bkd", "chakka", "hijra", "mental", "psycho", "chut", "land", "chumtiy", "chuty", "gandagi", "gandh", "gande", "ganda", "chamcha", "chamchi", "chamcho", "jhaatu", "jhaant", "jhaati", "phuddu", "phudda", "phudi", "bakwaas", "bakwas", "bakchodi", "faltu", "faltugiri", "behen", "behenki", "behenchod", "behenchodi", "sala", "saley", "saleya", "sali", "sale"],
    "hindi_variations": ["bhosdike", "bhosdiki", "bhosdiyo", "bhosdwa", "benchod", "benchodi", "bencho", "benchi", "maderchod", "madrchod", "madrchodi", "chutiye", "chutiyo", "chutiyon", "chutiyapa", "gandu", "gandwa", "gandiya", "gandhi", "launda", "laundiya", "laundebaaz", "haramzaada", "haramzaadi", "haramkhor", "kamini", "kaminey", "kamina", "randwe", "randwa", "randi", "katte", "kutya", "kutti", "suarwa", "suaria", "suwar", "bhakwas", "bhakwaas", "bhakkas", "matherchodi", "motherchodi", "terimaaki", "maakichut"],
    "english_core": ["fuck", "fuker", "fucker", "fucking", "fuckin", "fuk", "fck", "shit", "shitt", "shyt", "shite", "sht", "shat", "asshole", "ashole", "asswipe", "asshat", "assclown", "bastard", "bastrd", "basterd", "bastid", "bitch", "biotch", "biiitch", "bish", "whore", "hore", "hoar", "whoar", "whor", "slut", "slutt", "sloot", "dick", "dik", "dic", "dicc", "dickhead", "dickface", "cock", "cok", "c0ck", "cockhead", "cockface", "pussy", "pussi", "pusy", "pussie", "cunt", "cunty", "cuntface", "motherfucker", "mthrfkr", "mofo", "mf", "mutherfucker", "nigga", "niga", "nigger", "nigguh", "retard", "retarded", "tard", "idiot", "idot", "idiott", "idiat", "dumbass", "dumbbass", "dumass", "douche", "douchebag", "douchecanoe", "twat", "twatto", "wanker", "wank", "wankster", "prick", "pric", "dildo", "dildoe", "boner", "bonr", "bonar", "skank", "skanky", "hoe", "hoes", "hos"],
    "english_variations": ["fucker", "fukker", "fuccker", "fucck", "shitt", "shitti", "shytte", "assholee", "asholee", "assh0le", "bastardo", "bastardd", "bitchh", "biitch", "whoree", "whor", "slutty", "slutti", "slutts", "dickk", "dicc", "dikc", "cockk", "cokc", "c0ckk", "pussyy", "pussie", "cuntt", "cuntie", "cuntz", "mothafucka", "muthafucka", "mothafucker", "niggar", "niggarr", "tard", "dumazz", "dumaz", "dumbasss"],
    "arabic": ["خول", "قحبة", "عاهرة", "منيك", "كس", "زب", "لحس", "متناك", "عرص", "كلب", "حمار", "خنزير", "قرد", "شرموطة", "كسأمك", "أمك", "ابنالكلب", "ابنالقحبة", "ياخول", "ياعرص", "منيوك", "كسك", "زبر", "نيك", "نياكة", "كس أمك", "أخت القحبة"],
    "urdu": ["حرامزادہ", "بےعزت", "بےغیرت", "کمینہ", "بدکار", "ہرام", "ذلیل", "بےشرم", "کمینی", "بدمعاش", "چھتیا", "گانڈو", "چود", "مادرچود", "بھینچود", "زنا", "لنڈ", "چوت", "گانڈ"],
    "punjabi": ["saleya", "kamineya", "chada", "paji", "bhainchod", "madacho", "bhendi", "gandu", "chutiya", "lauda", "lund", "bhadwa", "bhainchodi", "raand", "kutta", "kutte", "suar", "harami", "kamini", "fuddu", "phuddu", "jhalli", "pagg", "bhen di", "mada cho", "sale da", "kamine da"],
    "marathi": ["झाला", "भाडवा", "चाट्या", "कुत्र्या", "मादरचोद", "भोकच्या", "कुत्र्याचीमाय", "झाली", "भोसडी", "गांडू", "लंड", "हरामी", "बेनचोद", "मदरचोद", "चोद", "चोदणे", "लावड", "कमिना", "बोक्या", "बोकड", "ढेक"],
    "bengali": ["মাদারচোদ", "বেনচোদ", "চোদা", "গু", "হাগু", "মাগি", "শালা", "কুত্তা", "কুত্তি", "হারামি", "খানকি", "পোড়া", "ভোদা", "শালী", "বোকা", "গাধা", "ভেড়া", "মাগির পোলা", "কুত্তার বাচ্চা"],
    "tamil": ["சண்டி", "புண்டை", "ஒத்த", "பேண்டி", "தாயோளி", "மூடன்", "கழுதை", "பன்றி", "சோத்து", "கூத்து", "தெய்வமே", "போக்க", "போலி", "அசிங்கம்", "முட்டாள்"],
    "telugu": ["లంజ", "పోక", "ముండ", "తిండి", "దొంగ", "పిచ్చి", "గాడు", "చెడు", "కొత్త", "బుర్ర", "కుక్క", "పిచ్చివాడు", "బుద్ధిలేని", "గొడ్డు", "మొండి", "చెడ్డ"],
    "malayalam": ["പട്ടി", "തെവിടിയ", "മണ്ടൻ", "പോക്ക", "കഴുത", "പന്നി", "ചൂടുള്ള", "കുണ്ട", "തേവിടി", "പുണ്ടി", "മോശം", "പാഴ്", "വട്ട", "ഗൂഢ", "ചണ്ഡാളൻ"],
    "kannada": ["ಸುಲಿ", "ಹೆಡ್ಡ", "ಕುತ್ತಿಗೆ", "ಲಂಜೆ", "ಪೋಕ", "ಗಾಂಡು", "ಲುಂಡಿ", "ಬೆಂಚೋದ್", "ಮದರ್ಚೋದ್", "ನಾಯಿ", "ಹಂದಿ", "ಕತ್ತೆ", "ಮೂರ್ಖ", "ಹುಚ್ಚ"],
    "gujarati": ["ચોતિયું", "હરામખોર", "ગાંડું", "લુચ્ચું", "કમીના", "ભાંડ", "લાંડ", "ગાંડો", "બગડેલ", "કૂતરો", "સૂવર", "બકવાસ", "ફાલતુ"],
    "odia": ["ଗଧ", "ଶୁଆର", "ଚୋତା", "ମାରିବା", "ବୋକା", "ହରାମୀ", "କୁକୁର", "ଗାଡ", "ଲଣ୍ଡ", "ଚୁତ", "ବସ୍ତା"],
    "nepali": ["गाँड", "चाक", "बोक्सी", "भाड", "गाण्डु", "चुत", "लौडा", "हरामी", "कुकुर", "मादरचोद", "बेन्चोद", "भोसडी", "चुच्चे"],
    "persian": ["هرامزاده", "کون", "کس", "گاو", "کوس", "گوز", "گا", "گو", "خار", "پدرسگ", "مادرجنده", "جنده", "خواهر"],
    "turkish": ["sikik", "orospu", "piç", "kahpe", "amcık", "göt", "sik", "yara", "sıçmak", "ibne", "püşt", "götveren", "siktir", "ananı", "babanı", "am"],
    "russian": ["хуй", "пизда", "блядь", "гандон", "мудак", "сука", "ебать", "залупа", "хуесос", "пидор", "мразь", "долбоёб", "редиска", "козёл", "овца", "манда", "шлюха"],
    "spanish": ["puta", "cabron", "coño", "joder", "marica", "pendejo", "chingada", "puto", "hijodeputa", "mecago", "culero", "güey", "pendejada", "chingar", "carajo", "mierda", "putamadre", "verga", "chocha"],
    "french": ["putain", "merde", "connard", "salope", "enculé", "bâtard", "pute", "nique", "couille", "bite", "chier", "con", "gros", "filsdepute", "petasse", "gouine", "pd"],
    "german": ["scheiße", "fick", "arsch", "hure", "nutte", "mutterficker", "verpiss", "fotze", "schlampe", "wichser", "arschloch", "mist", "verdammt", "hurensohn", "fick dich", "lecker"],
    "italian": ["cazzo", "coglione", "puttana", "stronzo", "merda", "figa", "minchia", "fottuto", "porca", "troia", "bastardo", "stronza", "testadicazzo", "vaffanculo", "mignotta", "zoccola"],
    "portuguese": ["caralho", "puta", "merda", "foder", "buceta", "viado", "porra", "fodase", "arrombado", "rola", "cu", "pica", "bosta", "cacete", "xota", "desgraça", "corno"],
    "dutch": ["kut", "lul", "neuken", "hoer", "klote", "kanker", "tyfus", "tering", "krijg", "stront", "slet", "eikel", "godverdomme", "mof"],
    "swedish": ["fan", "helvete", "skit", "kuk", "fitta", "horunge", "jävla", "satans", "dum", "fanskap", "knulla", "hora"],
    "polish": ["kurwa", "chuj", "pierdolić", "spierdalaj", "jebać", "dupa", "gówno", "zajebisty", "kutas", "cipa", "skurwiel", "dziwka", "jebany", "pizda"],
    "greek": ["μαλάκας", "πούστης", "γαμώ", "πούτσα", "μήτρα", "σκύλα", "μαλακία", "πουτάνα", "γαμήσι", "κώλος", "ψωλή", "αρχίδι", "παπάρας", "καριόλης"],
    "thai": ["เหี้ย", "ควย", "เย็ด", "สัส", "กาก", "ห่า", "มึง", "กู", "โง่", "สัตว์", "แรด", "กระ", "ตอแหล", "จัญไร"],
    "vietnamese": ["địt", "lồn", "cặc", "đụmá", "nứng", "bướm", "hãm", "cu", "phò", "điếm", "thằngchó", "đĩ", "cút"],
    "indonesian": ["anjing", "kontol", "memek", "ngentot", "bangsat", "jancok", "tai", "asw", "goblok", "bajingan", "sialan", "brengsek", "kampret", "tolo", "pecun", "keparat"],
    "tagalog": ["putangina", "gago", "ulol", "bobo", "tanga", "tarantado", "punyeta", "leche", "hinampak", "bwisit", "yawa", "pisti", "gilas", "hayup", "ungas", "inutil", "walang"],
    "swahili": ["mboo", "kuma", "nyonyo", "mbwa", "harami", "fala", "punda", "ng'ombe", "mpumbavu", "mbaya", "mjinga", "mnyonge", "mhuni"],
    "japanese": ["くそ", "しね", "バカ", "アホ", "カス", "まんこ", "ちんこ", "おっぱい", "くず", "ばかやろう", "あんた", "きちがい", "やりまん", "死ね", "消えろ"],
    "korean": ["씨발", "미친", "나쁜", "개새끼", "병신", "좆", "보지", "엄마", "자지", "썅", "또라이", "빡치", "눈깔", "돼지", "꺼져", "죽어"],
    "chinese_simplified": ["操", "妈", "贱", "死", "傻逼", "他妈的", "王八蛋", "杂种", "狗屎", "畜生", "混蛋", "白痴", "神经病", "滚蛋", "去死"],
    "chinese_traditional": ["操", "媽", "賤", "死", "傻逼", "他媽的", "王八蛋", "雜種", "狗屎", "畜生", "混蛋", "白痴", "神經病", "滾蛋", "去死"],
    "obscene_abbreviations": ["bsdk", "bhsdk", "mkc", "bkc", "mc", "bc", "fuk", "shitt", "ass", "btch", "fck", "sht", "cunt", "dck", "cok", "puss", "whr", "mdc", "bdc", "mdfk"],
    "leet_speak": ["b45d1k3", "b3nch0d", "m4d4rch0d", "chut1y4", "g4ndu", "l4und4", "bh4dw4", "f4ck", "sh1t", "4ssh0l3", "b1tch", "wh0r3", "slut", "d1ck", "c0ck", "puss1", "cunt", "m0th3rfuck3r", "n1gg4", "r3t4rd", "stup1d", "dumb4ss", "tw4t", "w4nk3r", "pr1ck", "d1ld0", "b0n3r"],
    "compound_gaalis": ["bhosdikechutiye", "bhenchodlauda", "madarchodsala", "chutiyagandu", "fuckingshit", "assholebitch", "motherfuckingcunt", "dickheadcock", "bhenkaluda", "terimaakichod", "maakalauda", "behankalauda", "gaandfat", "lodale", "chutiyabana", "gandusala", "teri maki", "teri maa ki", "teri behen ki", "teri bhen ki", "ma ki chut", "maa ki chut", "bhen ki chut", "behen ki chut", "ma ka bhosda", "maa ka bhosda", "bhen ka bhosda", "teri ma ki chut", "teri maa ki chut", "teri bhen ki chut"],
    "special_obfuscated": ["bhosdi", "bhenchod", "madarchod", "chutiya", "gandu", "lauda", "bhadwa", "fuck", "shit", "asshole", "bitch", "whore", "slut", "dick", "cock", "cunt", "m a a k i", "m a a k a", "b h e n k i", "t e r i m a a k i", "m@ki", "m@@ki", "b3nki", "ch0d", "g4nd"],
    "hindi_common_phrases": ["teri maa ki", "teri ma ki", "teri bhen ki", "teri behen ki", "maa ki", "ma ki", "bhen ki", "behen ki", "maa ka", "ma ka", "bhen ka", "behen ka", "maa chud", "ma chud", "bhen chud", "behen chud", "maa ka bhosda", "bhen ka bhosda", "maa ka lund", "bhen ka lund", "maa ka lauda", "bhen ka lauda", "maa ki chut", "bhen ki chut", "maa ki gand", "bhen ki gand", "teri maa ka", "teri bhen ka", "teri maa ka bhosda", "teri bhen ka bhosda", "ma chod", "bhen chod", "behen ki chut", "maaki chut", "teri maaki chut", "maa ka loda", "bhen ka loda", "maa ka gand", "bhen ka gand", "maa ka chut", "bhen ka chut", "maa ki gand mar", "bhen ki gand mar", "maa ki chut mar", "bhen ki chut mar", "maki", "maaki", "teri maki", "terimaaki"],
    "hindi_slang": ["chutiya", "gandu", "lauda", "lund", "bhadwa", "harami", "kamina", "randi", "kutta", "suar", "bhak", "bakwas", "faltu", "chakka", "hijra", "mental", "psycho", "phuddu", "jhaatu", "chamcha", "sala", "sali"],
    "english_slang": ["dumb", "stupid", "idiot", "moron", "loser", "jerk", "ass", "damn", "hell", "crap", "sucks", "suck", "sux", "wtf", "omg", "stfu", "gtfo", "lmfao", "rofl", "piss", "pissed", "pissing", "pisser", "screw", "screwed", "screwing", "crappy", "crapper", "bull", "bullshit", "bullcrap", "goddamn", "goddammit", "goshdarn"],
}

# ─── EXTRA HINDI / HINGLISH / ENGLISH WORDS + OBFUSCATED SPELLINGS ───
EXTRA_BAD_WORDS = [
    "madarchod", "madarch0d", "maderchod", "madharchod", "madarchood", "mc",
    "behenchod", "bhenchod", "bahanchod", "behnchod", "bhench0d", "b3henchod",
    "bhosdike", "bhosdika", "bhosdi", "bhosda", "bhosadike", "bhosrika",
    "bsdk", "b.s.d.k", "b_s_d_k",
    "chutiya", "chutiye", "chutiyapa", "chutiyaa", "ch0tiya", "ch00tiya",
    "gandu", "gandua", "gand", "gaand", "gandmara", "gaandmara",
    "lund", "loda", "lauda", "laude", "lavda", "lavde", "lawde", "lodu",
    "randi", "raand", "harami", "haraami", "kamina", "kamine", "saala", "saale",
    "bkl", "bklol", "mkc", "bc",
    "fuck", "fucker", "fucking", "motherfucker", "shit", "bullshit", "bitch",
    "bastard", "asshole", "dickhead", "dumbass", "son of a bitch",
]
DESIGNED_BAD_WORDS = [
    "b@sd", "b@#sdk", "b@sdk", "b$dk", "b.s.d.k", "b_s_d_k", "b-s-d-k",
    "m@darchod", "m@darch0d", "m4darch0d", "m.a.d.a.r.c.h.o.d",
    "b3henchod", "b3h3nch0d", "bhench0d", "b.h.e.n.c.h.o.d",
    "ch0tiya", "ch00tiya", "chut1ya", "c.h.u.t.i.y.a",
    "g@ndu", "g@nd", "g4ndu", "l@vde", "l@uda", "l0da",
    "f@ck", "f*ck", "f**k", "fu.ck", "f_u_c_k",
    "sh1t", "sh!t", "b!tch", "a$$hole", "d!ckhead",
]

for _w in EXTRA_BAD_WORDS + DESIGNED_BAD_WORDS:
    if _w and _w not in BAD_WORDS:
        BAD_WORDS.append(_w)

# Merge every group into BAD_WORDS (no duplicates).
for _words in MASS_WORD_GROUPS.values():
    for _w in _words:
        if _w and _w not in BAD_WORDS:
            BAD_WORDS.append(_w)
