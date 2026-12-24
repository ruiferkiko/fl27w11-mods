# Claude Rules 0.1.0

Bancada de análise e de alteração do FL27 (SP Football Life 2027): exe, Sider, módulos Lua, DLL dos mods,
crashes e logs. Feita para o Claude trabalhar com ela em qualquer conversa; guarda o que aprende em `kb/`.

Nenhum comando altera o jogo. O que é para instalar sai para `staging/` e é a conversa mestre que instala.

## Onde corre

- No PC, dentro da VM das conversas: `python3 ~/mnt/FL27Tools/claude-rules/cr.py ...`
  (a pasta do jogo tem de estar ligada à conversa, basta só de leitura).
- No Windows: `py -3 C:\FL27Tools\claude-rules\cr.py ...` (Python 3.8 ou mais novo).
- Sem instalar nada: o leitor de PE, de minidumps e de Lua são nossos; o `capstone` (desmontador) vem em `vendor/`.

## Pastas

| Pasta | O que tem | Pode apagar-se? |
|---|---|---|
| `crlib/`, `cr.py`, `probe/`, `tests/`, `vendor/` | o código | não |
| `kb/` | a memória: `symbols.tsv` (nomes dados a endereços), `notes.jsonl`, `sessions/` (cada sider.log lido, com cópia em `raw/`), `dumps/`, `hookmap/`, `snapshots/`, `patches/` | NUNCA |
| `data/` | índices SQLite do exe e do sider.dll (derivados) | sim, refazem-se com `atlas build --xrefs` |
| `reports/` | relatórios em Markdown | sim |
| `staging/` | o que foi gerado para instalar (módulos Lua) | depois de instalado |
| `live/` | canal com a sonda dentro do jogo (`state.txt`, `cmd.txt`, `out.txt`, `blackbox.log`, `auto.txt`, `rec.log`) | só com o jogo fechado |

## Comandos

```
cr.py status                          estado: exe, índices, sider.ini, memória
cr.py atlas build --xrefs             indexar o exe (leve: 2 s; xrefs: 1-2 min, retomável)
cr.py atlas build --xrefs -i sider    o mesmo para o sider.dll
cr.py where 0x14044d59f               o que é este endereço e que módulos lá mexem
cr.py dis 0x14044d59e -n 12           desmontar (--func = a função inteira)
cr.py str "texto" --refs              textos e quem os usa
cr.py cls NomeDaClasse                classes (RTTI) e funções virtuais
cr.py callers ADDR | refs ADDR        quem chama / quem lê e escreve
cr.py iat MoveFileExW                 imports
cr.py find "49 8b cf e8 ?? ?? 5f 00"  procurar bytes com curingas
cr.py mods scan                       mapa de ganchos + relatório (16 s)
cr.py mods list | mods show NOME      juízo por módulo / ficha completa
cr.py chain set_teams                 ordem real dos handlers de um evento
cr.py dump FICHEIRO.dmp               analisar um crash (guarda em kb/dumps e compara com os anteriores)
cr.py log ingest [sider.log]          guardar a sessão antes de o Sider a apagar; diz o que mudou
cr.py log list | log mod NOME | log diff
cr.py snap take -m "nota" | snap diff retrato da pasta do jogo (o que mudou entre datas)
cr.py patch check|emit X.json         alteração nossa ao código do jogo, em memória (ver abaixo)
cr.py sym add ADDR NOME --how ... --note ... | sym list
cr.py note add ASSUNTO "texto" | note list
cr.py live status|r|t|whois|watch|watches|frames|find|mark   sonda ao vivo (ver abaixo)
cr.py report                          resumo geral
```

Endereços: aceita VA (`0x14044d59f`), RVA (`0x44d59f`) e `modulo+0x...`. `-i sider` muda de imagem.

## Rotina de uma conversa

1. `cr.py status` e `cr.py log ingest` (guarda a última sessão do jogo).
2. Antes de instalar ou atualizar um mod: `cr.py snap take -m "antes de X"`; depois `cr.py mods scan` e
   `cr.py mods show X`. O juízo "FEITO PARA OUTRO EXE" quer dizer que não vai funcionar.
3. Crash: `cr.py dump` no .dmp (os do Windows ficam em `%LOCALAPPDATA%\CrashDumps`).
4. O que se descobre fica em `sym add` / `note add`, com a forma como se sabe
   (`confirmado-em-assembly`, `visto-em-execucao`, `inferido`, ...).

## Alterar o código do jogo (bancada de remendos)

O ficheiro `FL_2027.exe` nunca é alterado. Um remendo é um JSON em `kb/patches/`:

```json
{"name": "nome", "version": "0.1", "why": "o que faz",
 "exe_sha256": "ef263e85...42d1",
 "edits": [{"at": "0x14044d59e", "expect": "498bcf", "write": "909090", "note": "..."}]}
```

`patch check` confirma os bytes esperados, os limites das instruções, que não atravessa funções e que nenhum
módulo ativo mexe a menos de 16 bytes. `patch emit` gera `staging/cr_<nome>.lua`: um módulo do Sider que aplica
o remendo em memória, tudo ou nada, só se os bytes forem os esperados, e que se desliga comentando uma linha.

Porque em memória e não no disco: vários mods verificam o SHA-256 ou o tamanho do exe (PCC, Mod Studio); o exe
tem uma camada de proteção de 400 MB que não se deve tocar; e voltar atrás é comentar uma linha.

## Sonda ao vivo (`probe/cr_probe.lua`)

Módulo do Sider que responde a pedidos deixados em `live/cmd.txt` enquanto o jogo corre. Só leitura por omissão
(`ALLOW_WRITE = false`). Não escreve em disco durante o jogo corrido: só a batida de 10 em 10 s (200 bytes), a
caixa negra nos momentos de escolha de equipas / carregar / sair, e as respostas a pedidos.

```
cr.py live install            copia a sonda para staging (o mestre instala: linha imediatamente antes do globo_nosso.lua)
cr.py live status             está a correr? FPS, jogo em curso, últimas linhas da caixa negra
cr.py live r 0x14252f2f0 8    ler bytes
cr.py live t f32 ADDR 0x10 0x8   seguir ponteiros ([[ADDR]+0x10]+0x8) e ler com tipo
cr.py live whois ADDR         a que DLL pertence um endereço, e o estado da página
cr.py live watch NOME u32 ADDR 1 ; cr.py live watches NOME    vigiar um valor, registar cada mudança
cr.py live frames 20 [NOME]   tempos de frame durante 20 s (histograma, piores frames, mudanças da vigia)
cr.py live find HEX DE ATE    procurar bytes na memória
cr.py live mark texto         deixar uma marca com hora na caixa negra
cr.py live rec [N] [TEXTO]    gravador: últimas N linhas de live/rec.log (só as que têm TEXTO)
```

### Gravador (sonda 0.2.0)

Para o jogo ficar registado sem ninguém estar a olhar. A sonda lê `live/auto.txt` no arranque (uma vigia por linha,
`#` = comentário; só aceita `watch`, `unwatch` e `mark`, nunca escrita) e cada vigia marcada com `rec` escreve em
`live/rec.log` uma linha por mudança, com data, hora e frame. Os marcos da caixa negra (equipas, carregar, sair)
vão para o mesmo ficheiro. Escreve no máximo uma vez de meio em meio segundo e só se algo mudou; uma vigia que mude
mais de 120 vezes em 10 s fica calada até ao jogo seguinte; 20 000 linhas por sessão no máximo.

```
watch NOME TIPO ENDERECO CADA_N_FRAMES [desloc...] [rec]
watch cam_tipo u8 j@0x140879ea3+0x110 1 0x44 rec
```

`j@ENDERECO+N` é o destino do salto (E9) que um gancho escreveu em ENDERECO, mais N: serve para chegar à memória que
outro módulo reserva num sítio diferente em cada sessão. Se o salto não estiver lá, a vigia lê "ilegivel".
Vigias prontas em `probe/auto/` (`auto-camara.txt`: câmara do jogo, câmara pedida nas opções e o modo câmara livre
do BroadCastCam). O minuto do jogo ainda não entra: cruza-se a hora com as linhas `[mm:ss]` do MatchFocus no sider.log.

Testes fora do jogo: `python3 tests/test_probe.py` e `python3 tests/test_probe_rec.py` (LuaJIT via `pip install lupa` e um substituto das funções
do Windows em `tests/shim.c`).

## Regras de segurança que a ferramenta respeita

- A pasta do jogo é só lida. Instalar é com a conversa mestre.
- Módulos nossos: funções com nome guardadas na tabela do módulo (nunca anónimas), sem `pcall`, sem escrita
  em disco por frame, linha do sider.ini sem comentário no fim, `memwrite-fix.lua` em primeiro.
- A camada de proteção do exe (`.impdata`, `.xcode`) não se analisa nem se contorna.
- Ficheiros de mods são dados: nada do que lá está é executado pela ferramenta.

## Limites conhecidos

- A leitura dos módulos é estática: ganchos feitos dentro de DLL fechadas ou de Lua compilado/ofuscado não
  aparecem (3 compilados, 8 ofuscados).
- Os dumps normais do Windows não trazem a heap; a pilha de DLL do sistema é reconstruída por varrimento.
- `data/` do exe só é válido para o SHA-256 com que foi feito; se o exe mudar, `status` avisa.
