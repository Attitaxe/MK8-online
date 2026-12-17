"""Rustendo online play, applied to a verified runtime build copy after toolchain/infinity.py."""


def prepare(runtime):
    def edit(relative, old, new):
        path = runtime/relative
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'Rustendo boundary changed: {relative}: {old[:80]}')
        path.write_text(text.replace(old, new), encoding='utf-8')

    # The game reads its NEX WebSocket one byte at a time and polls the socket before each read. TLS decrypts a whole
    # record at once, so the socket is empty while bytes wait in the TLS buffer: each poll then sat out its 100 ms
    # timeout and a 180-byte reply took 18 s. The poll now sees the bytes the TLS layer still holds.
    edit('services/bsd.h', 'int bsd_sock_wait(BsdSock *s, bool write, int timeout_ms);',
         'int bsd_sock_wait(BsdSock *s, bool write, int timeout_ms);\n'
         '// Plaintext the socket\'s TLS connection holds for the game (services/ssl.c): it counts as readable.\n'
         'void bsd_sock_set_tls_buffered(BsdSock *s, size_t n);')
    edit('services/bsd_host.c', '    uint8_t *canned;                   // the answer that stands in for the stream (NULL: the real one)',
         '    volatile size_t tls_buffered;      // decrypted bytes its TLS connection still holds\n'
         '    uint8_t *canned;                   // the answer that stands in for the stream (NULL: the real one)')
    edit('services/bsd_host.c', 'void bsd_sock_unref(BsdSock *s) {',
         'void bsd_sock_set_tls_buffered(BsdSock *s, size_t n) { s->tls_buffered = n; }\n\nvoid bsd_sock_unref(BsdSock *s) {')
    edit('services/bsd_host.c', '''        if (ss[i]) ss[i]->polls++;
''', '''        if (ss[i]) ss[i]->polls++;
        if (ss[i] && ss[i]->tls_buffered && (p[i].events & POLLIN))  // (TLS holds bytes: readable now)
            revents[i] = ev_from_host(POLLIN, events[i]), ready++;
''')
    edit('services/ssl.c', '''    if (!peek) memmove(c->peek, c->peek + n, c->npeek - n), c->npeek -= n, c->recvd += n;
''', '''    if (!peek) memmove(c->peek, c->peek + n, c->npeek - n), c->npeek -= n, c->recvd += n;
    if (c->sock) bsd_sock_set_tls_buffered(c->sock, c->npeek + mbedtls_ssl_get_bytes_avail(&c->ssl));
''')

    # A Rustendo server is an Infinity server (net/mk8_infinity.h) with two differences, both set by the launcher:
    # RECOMP_RUSTENDO_NAT, the second NAT check server's own address (both NAT checks answer on the game's real ports
    # 10025/10125, so nothing is remapped), and a certificate checked against the Rustendo CA under the host name the
    # game asked for (its SNI, which the server's certificate lists), since one server serves many hosts by SNI.
    infinity = 'net/mk8_infinity.h'
    edit(infinity, 'static char inf_name[256];\n',
         'static char inf_name[256];\nstatic uint32_t inf_nat;  // Rustendo: the second NAT check server (0: not Rustendo)\n')
    edit(infinity, '    return !inf_name[0] ? NET_TRUST_ANY :', '    return !inf_name[0] && !inf_nat ? NET_TRUST_ANY :')
    edit(infinity, '    if (!inf_name[0] && !net_ip_is_local(ip)) {', '''    const char *nat = getenv("RECOMP_RUSTENDO_NAT"), *ca = getenv("RECOMP_NET_TLS_CA");
    inf_nat = 0;
    if (nat && *nat && (!parse_ip(nat, &inf_nat) || !inf_nat || !ca || !*ca)) {
        LOG("[net] backend rustendo: needs the NAT check server's address and the Rustendo CA\\n");
        return false;
    }
    if (!inf_name[0] && !inf_nat && !net_ip_is_local(ip)) {''')
    edit(infinity, '    bool second = *ip == MK8_NAT_SECOND;\n',
         '    if (inf_nat) return;  // (Rustendo: real NAT check servers on their own ports)\n'
         '    bool second = *ip == MK8_NAT_SECOND;\n')
    edit(infinity, '    if (net_backend() != NET_BACKEND_INFINITY || *ip != inf_ip ||',
         '    if (net_backend() != NET_BACKEND_INFINITY || inf_nat || *ip != inf_ip ||')
    edit('net/netcfg.c', ', MK8_NAT_SECOND, "second NAT check", true);',
         ', inf_nat ? inf_nat : MK8_NAT_SECOND, "second NAT check", true);')
