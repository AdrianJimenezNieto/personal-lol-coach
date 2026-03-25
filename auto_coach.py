import requests
import json

# ==========================================
# ⚙️ CONFIGURACIÓN DEL JUGADOR Y API
# ==========================================
API_KEY = "aqui la api key" # Pega aquí tu clave de Riot
GAME_NAME = "adriaNNNNNNNNN"            # Tu nombre (ej: Faker)
TAG_LINE = "EUW"                  # Tu tag (ej: EUW o 1234)
REGION = "europe"                 # "europe" para EUW/EUNE, "americas" para NA/LAS/LAN

headers = {"X-Riot-Token": API_KEY}

def ms_a_min_seg(ms):
    """Formatea milisegundos a MM:SS"""
    segundos_totales = ms // 1000
    return f"{segundos_totales // 60:02d}:{segundos_totales % 60:02d}"

# ==========================================
# 🚀 1. PETICIONES A LA API (Descarga automática)
# ==========================================
def obtener_datos_partida():
    print(f"🔍 Buscando perfil de {GAME_NAME}#{TAG_LINE}...")
    
    # 1. Obtener PUUID
    res_cuenta = requests.get(f"https://{REGION}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{GAME_NAME}/{TAG_LINE}", headers=headers)
    if res_cuenta.status_code != 200:
        return None, None, f"Error buscando cuenta. ¿Está bien la API Key? ({res_cuenta.status_code})"
    puuid = res_cuenta.json()['puuid']

    # 2. Obtener la última partida
    res_matches = requests.get(f"https://{REGION}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids?start=0&count=1", headers=headers)
    if not res_matches.json(): return None, None, "No se encontraron partidas recientes."
    match_id = res_matches.json()[0]
    print(f"🎮 Última partida encontrada: {match_id}")

    # 3. Descargar Match Data (General) y Timeline
    print("📥 Descargando datos y telemetría de la partida...")
    match_data = requests.get(f"https://{REGION}.api.riotgames.com/lol/match/v5/matches/{match_id}", headers=headers).json()
    timeline_data = requests.get(f"https://{REGION}.api.riotgames.com/lol/match/v5/matches/{match_id}/timeline", headers=headers).json()

    return match_data, timeline_data, puuid

# ==========================================
# 🧠 2. PROCESAMIENTO Y CRUCE DE DATOS
# ==========================================
def mapear_jugadores(match_data, mi_puuid):
    """Identifica quién eres tú, tu rol y mapea los campeones de la partida"""
    mi_info = {}
    rival_info = {'id': None, 'campeon': 'Desconocido'}
    mapa_campeones = {}

    participantes = match_data['info']['participants']
    
    for p in participantes:
        p_id = p['participantId']
        mapa_campeones[p_id] = p['championName']
        
        # ¿Eres tú?
        if p['puuid'] == mi_puuid:
            mi_info = {
                'id': p_id,
                'campeon': p['championName'],
                'rol': p.get('teamPosition', 'NONE'),
                'equipo': p['teamId']
            }
            
    # Buscar al rival (Mismo rol, distinto equipo)
    for p in participantes:
        if p.get('teamPosition') == mi_info.get('rol') and p['teamId'] != mi_info.get('equipo') and mi_info.get('rol') != 'NONE':
            rival_info = {'id': p['participantId'], 'campeon': p['championName']}
            break

    return mi_info, rival_info, mapa_campeones

# ==========================================
# 🎬 3. ANÁLISIS DEL TIMELINE (El Coach)
# ==========================================
def analizar_partida(match_data, timeline_data, mi_puuid):
    yo, rival, campeones = mapear_jugadores(match_data, mi_puuid)
    
    print(f"\n=== 👤 CONTEXTO DE LA PARTIDA ===")
    print(f"Tú: {yo['campeon']} ({yo['rol']})")
    print(f"Tu rival directo: {rival['campeon']}")
    print(f"=================================\n")

    mi_id = yo['id']
    momentos_clave = []
    historial_cs = []
    
    frames = timeline_data['info']['frames']

    for frame in frames:
        ms = frame['timestamp']
        minuto = ms // 60000
        tiempo = ms_a_min_seg(ms)

        # Buscar Peleas y Objetivos
        for evento in frame.get('events', []):
            tipo = evento.get('type')
            
            if tipo == 'CHAMPION_KILL':
                victima_id = evento.get('victimId')
                asesino_id = evento.get('killerId')
                
                asesino_nombre = campeones.get(asesino_id, "Torre/Minion")
                victima_nombre = campeones.get(victima_id, "Desconocido")
                
                if asesino_id == rival['id']: asesino_nombre += " (RIVAL)"
                if victima_id == rival['id']: victima_nombre += " (RIVAL)"

                if victima_id == mi_id:
                    momentos_clave.append({'ms': ms, 'tiempo': tiempo, 'tipo': '🔴 MUERTE', 'desc': f"Te mata {asesino_nombre}."})
                elif asesino_id == mi_id:
                    momentos_clave.append({'ms': ms, 'tiempo': tiempo, 'tipo': '🟢 KILL', 'desc': f"Matas a {victima_nombre}."})
                    
            elif tipo == 'ELITE_MONSTER_KILL' and evento.get('killerId') == mi_id:
                momentos_clave.append({'ms': ms, 'tiempo': tiempo, 'tipo': '🐉 OBJETIVO', 'desc': f"Aseguras {evento.get('monsterType')}."})

        # Registrar CS
        datos_jugador = frame.get('participantFrames', {}).get(str(mi_id))
        if datos_jugador:
            cs = datos_jugador.get('minionsKilled', 0) + datos_jugador.get('jungleMinionsKilled', 0)
            historial_cs.append({'minuto': minuto, 'ms': ms, 'tiempo': tiempo, 'cs': cs})

    # Analizar huecos de Farm (Midgame)
    for i in range(len(historial_cs) - 3):
        inicio, fin = historial_cs[i], historial_cs[i + 3]
        if inicio['minuto'] >= 14 and (fin['cs'] - inicio['cs']) < 10:
            momentos_clave.append({
                'ms': inicio['ms'], 'tiempo': f"{inicio['tiempo']} - {fin['tiempo']}",
                'tipo': '⚠️ MACRO', 'desc': f"Hueco de farm: Solo {fin['cs'] - inicio['cs']} CS en 3 min."
            })

    # Imprimir línea de tiempo final
    momentos_ordenados = sorted(momentos_clave, key=lambda x: x['ms'])
    ultimo_min_alerta = -10 

    print("=== 🎬 LÍNEA DE TIEMPO AUTOMÁTICA ===")
    for m in momentos_ordenados:
        if m['tipo'] == '⚠️ MACRO':
            minuto = m['ms'] // 60000
            if (minuto - ultimo_min_alerta) < 3: continue
            ultimo_min_alerta = minuto
        print(f"[{m['tiempo']}] {m['tipo'].ljust(12)} | {m['desc']}")


# ==========================================
# 🎯 EJECUCIÓN PRINCIPAL
# ==========================================
if __name__ == "__main__":
    match_data, timeline_data, puuid_o_error = obtener_datos_partida()
    
    if match_data and timeline_data:
        analizar_partida(match_data, timeline_data, puuid_o_error)
    else:
        print(f"Error crítico: {puuid_o_error}")