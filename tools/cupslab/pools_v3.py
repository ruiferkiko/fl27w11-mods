import json, os, re, unicodedata, sys
POOLS = {
'Other Europe (64)': ["Leicester City","Fortuna Düsseldorf","Covilhã","Rapid Wien","Austria Wien","Hammarby","AIK","Djurgården","Mjällby","Häcken","Rosenborg","Brann","Lillestrøm","Viktoria Plzeň","Jablonec","Baník Ostrava","Rijeka","Osijek","Vojvodina","Győri ETO","Paks","Debrecen","Újpest","CFR Cluj","Rapid București","Universitatea Craiova","Dinamo București","Levski","CSKA Sofia","Spartak Trnava","Dunajská Streda","Celje","Olimpija","Maribor","Borac","Zrinjski","Zorya","Maccabi Haifa","Maccabi Tel","Hapoel Be'er Sheva","APOEL","AEK Larnaca","Kairat","Astana","Shamrock Rovers","Shelbourne","Linfield","New Saints","KuPS","Breiðablik","Víkingur","Iberia 1999","Dinamo Tbilisi","Ararat-Armenia","Riga","Flora","BATE","Egnatia","Ballkani","Shkëndija","Budućnost","Dudelange","Hamrun","Lincoln Red Imps"],
'Other South America (54; + the game\'s own 10)': ["Emelec","Universidad Católica","Cuenca","Orense","Mushuc Runa","Técnico Universitario","Delfín","El Nacional","Always Ready","Blooming","Oriente Petrolero","San José","Nacional Potosí","Independiente Petrolero","Aurora","Guabirá","Guaraní","Club Nacional","Trinidense","Luqueño","Ameliano","2 de Mayo","Rubio Ñu","Recoleta","Caracas","Táchira","La Guaira","Carabobo","Monagas","Metropolitanos","Puerto Cabello","UCV","Fortaleza","Ceará","Sport Recife","Juventude","Goiás","Guarani","Godoy Cruz","San Martín de San Juan","Colón","San Martín de Tucumán","Quilmes","Cobreloa","Unión Española","Santiago Wanderers","Envigado","Real Cartagena","Deportes Quindío","Jorge Wilstermann","Portuguesa","Estudiantes de Mérida","César Vallejo","Rentistas"],
'Other North America (40)': ["Phoenix Rising","Louisville City","Sacramento Republic","Tampa Bay Rowdies","San Antonio","Colorado Springs","Forge","Cavalry","Atlético Ottawa","Vancouver FC","Morelia","Leones Negros","Saprissa","Alajuelense","Herediano","Cartaginés","Municipal","Comunicaciones","Xelajú","Antigua","Olimpia","Motagua","Real España","Marathón","Alianza","FAS","Águila","Plaza Amador","Tauro","Sporting San Miguelito","Independiente","Real Estelí","Diriangén","Cavalier","Mount Pleasant","Defence Force","O&M","Cibao","Robinhood","Violette"],
'CAF Champions League (20)': ["Sundowns","Forces Armées","Pyramids","Ahly","Esperance","Berkane","Wydad","Raja","Zamalek","USM Alger","Mouloudia","Belouizdad","Kabylie","Orlando Pirates","Young Africans","Simba","Hilal Omdurman","Petro","Mazembe","Rivers United"],
'CAF Confederation Cup (20)': ["Masry","Kaizer Chiefs","Stellenbosch","Sfaxien","Azam","Maniema","Lupopo","Stade Malien","Horoya","Ahli Tripoli","ASEC","Asante Kotoko","Enyimba","Power Dynamos","Nouadhibou","Black Bulls","Coton Sport","Nairobi United","Vipers","Jaraaf"],
'AFC Champions League Two (24)': ["Seoul","Ulsan","Jeonbuk","Pohang","Daejeon","Buriram","Port","Ratchaburi","Bangkok United","Al Ain","Shabab Al-Ahli","Al Sadd","Duhail","Persepolis","Esteghlal","Tractor","Sepahan","Pakhtakor","Johor","Melbourne City","Shorta","Nasaf","Zawraa","Central Coast Mariners"],
'AFC Challenge League (24)': ["Gangwon","Suwon Samsung","Incheon","Pathum","Prachuap","Chiangrai","Chonburi","Rayong","Ayutthaya","Uthai Thani","Muangthong","Mohun Bagan","Persib","Cong An","Hussein","Lion City","Kuwait","Muharraq","Kitchee","Seeb","Arkadag","Ahed","Faisaly","Kaya"],
'OFC Pro League (20)': ["Auckland FC","South Melbourne","South Island United","Bula","Hekari","Solomon Kings","Tahiti United","Vanuatu United","Auckland City","Central Coast","Rewa","Galaxy","Hienghène","Pira","Vénus","Lautoka","Wellington Olympic","Ifira","Solomon Warriors","Henderson Eels"],
}
def norm(s): return re.sub(r'[^a-z0-9 ]', '', unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower())
idx = json.load(open(os.path.expanduser('~/gp/club_index.json')))
out = {}
for pool, names in POOLS.items():
    rows = []
    for n in names:
        q = norm(n); hits = [x for x in idx if q and q in norm(x[0])]
        rows.append((n, len(hits), '; '.join('%s [%s, %s]' % (h[0], h[1] or '-', h[2]) for h in hits[:3])))
    out[pool] = rows
    miss = [r[0] for r in rows if r[1] == 0]
    print('##', pool, len(names), 'missing:', miss)
json.dump(out, open(os.path.expanduser('~/mnt/FL27Tools/CupsLab/experiments/pools_v3_check.json'), 'w'), ensure_ascii=False, indent=1)
