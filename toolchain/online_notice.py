"""The notice MK8's Online Play shows without a network: how this build plays with others.

Upstream's notice (runtime/ui/online_rows.mm) asks SMM2 players to sign in to its community service (Nextendo
Network). MK8 4.0.1's Online Play works when the launcher starts the game on an Infinity server (Play on Infinity); races with
friends can also go through a room of the MK8-online launcher and the game's own LAN Play. CTGP starts offline and gets its own notice.
"""

OLD = '''        snprintf(t, sizeof t, "You're offline. The game needs its online service, even for Course Practice: open %s, "
                 "Online, and sign in to Nextendo Network.", menu);
'''
NEW = '''        (void)menu;  // MK8 (toolchain/online_notice.py): Online Play works only when the launcher starts the game on Infinity.
        snprintf(t, sizeof t, "%s", mk8_menu_text(mk8_menu_language(),
                 "To play online, close the game and start it with Play on Infinity, under Start game in the launcher. "
                 "For LAN races, join a room in the MK8-online launcher, then in Wireless Play hold L + R and press the left stick.",
                 "Para jogar online, feche o jogo e abra pelo botão Jogar no Infinity, abaixo de Iniciar jogo no launcher. "
                 "Para correr via LAN, entre numa sala do launcher e, no Wireless Play, segure L + R e aperte o analógico esquerdo.",
                 "Para jugar en línea, cierra el juego y ábrelo con Jugar en Infinity, debajo de Iniciar juego en el launcher. "
                 "Para carreras por LAN, entra en una sala del launcher y, en Wireless Play, mantén L + R y pulsa el stick izquierdo."));
'''
SIGNED_IN = "    if (nextendo_signed_in() && net_backend_setting() != NET_BACKEND_NEXTENDO)"
CTGP_NOTICE = '''    const char *pack = getenv("MK8_ROMFS_OVERLAY");
    if (pack && *pack)
        snprintf(t, sizeof t, "%s", mk8_menu_text(mk8_menu_language(),
                 "Online features are disabled when CTGP Deluxe is enabled. Please disable CTGP Deluxe to re-enable them.",
                 "Os recursos online ficam desativados com o CTGP Deluxe ativado. Desative o CTGP Deluxe para reativá-los.",
                 "Las funciones en línea se desactivan cuando CTGP Deluxe está activado. Desactiva CTGP Deluxe para volver a habilitarlas."));
    else if (nextendo_signed_in() && net_backend_setting() != NET_BACKEND_NEXTENDO)'''


def prepare(runtime):
    source = runtime/'ui/online_rows.mm'
    text = source.read_text(encoding='utf-8')
    if text.count(OLD) != 1 or text.count(SIGNED_IN) != 1:
        raise ValueError('Online notice boundary changed upstream')
    source.write_text(text.replace(SIGNED_IN, CTGP_NOTICE).replace(OLD, NEW), encoding='utf-8')

    source = runtime/'services/am.c'
    text = source.read_text(encoding='utf-8')
    old = '''    else snprintf(full, sizeof full, "%s If it's an online error: check that you're online (Course World's courses come "
                  "from TGRCode or your own server; TGRCode sometimes asks to wait a few seconds).", t);'''
    new = '''    else snprintf(full, sizeof full, "%s For launcher rooms, use LAN Play, not Wireless Play. "
                  "Join the launcher room, select Play in room, then hold L + R and click the left stick "
                  "at the game's main menu. For VPN invitations, use the host's VPN IP and allow UDP 47820.", t);'''
    if text.count(old) != 1:
        raise ValueError('Game error notice boundary changed upstream')
    source.write_text(text.replace(old, new), encoding='utf-8')
