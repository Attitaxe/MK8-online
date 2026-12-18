"""Rustendo online play, applied to a verified runtime build copy after toolchain/infinity.py."""


def prepare(runtime):
    def edit(relative, old, new):
        path = runtime/relative
        text = path.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError(f'Rustendo boundary changed: {relative}: {old[:80]}')
        path.write_text(text.replace(old, new), encoding='utf-8')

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
