# CS Analyzer

Análise pessoal das suas partidas Premier de CS2, a partir das demos. Roda só no seu computador.

## Instalar (Windows)

Baixe o `CS-Analyzer-Setup` mais recente em
[Releases](https://github.com/andregurgel/cs-analyzer/releases/latest) e abra. Não precisa de Python nem Node.
O app avisa quando sair uma versão nova.

O instalador ainda não tem assinatura digital: o Windows pode avisar que o aplicativo não é reconhecido ou,
com o Controle Inteligente de Aplicativos ligado, bloqueá-lo.

Projeto pessoal, sem vínculo com a Valve. A sincronização usa a sessão da Steam aberta no seu PC, por meio do
boiler-writter, que não é uma ferramenta oficial.

## Uso a partir do código

1. Na primeira vez: `powershell -ExecutionPolicy Bypass -File setup.ps1`
2. Abra pelo atalho **CS Analyzer** na Área de Trabalho ou no Menu Iniciar (endereço:
   http://127.0.0.1:8730). Ele encerra sozinho 10 minutos depois de você fechar a página.
3. Com a **Steam aberta e o CS2 fechado**, clique em **Sincronizar**.

A Steam informa só as partidas mais recentes (8 no teste) e as demos expiram: sincronize com
frequência. Demos baixadas dentro do CS2 também são importadas, ao abrir e ao sincronizar.

Ao abrir, o app sincroniza sozinho (dá para desligar em Configurações). Com o **CS2 aberto** ele avisa e
não sincroniza; se o jogo for aberto no meio, os downloads param.

Se mover a pasta do projeto, recrie o atalho com `powershell -ExecutionPolicy Bypass -File atalho.ps1`.
Se algo falhar, veja `%LOCALAPPDATA%\cs-analyzer\cs-analyzer.log` ou abra com `iniciar.cmd`, que mostra
os erros em uma janela.

Não há login: as partidas são consultadas pelo cliente Steam já aberto, com o
[boiler-writter](https://github.com/akiver/boiler-writter) (não é ferramenta oficial da Valve).

## Treinador IA (opcional)

Analisa uma partida por vez, na aba **Treinador IA**, e resume a evolução a partir de 3 partidas
analisadas. Só roda quando você clica. As instruções são as mesmas para qualquer IA
(`backend/cs_analyzer/ai/prompt.py`), e dicas que não citam um lance real da demo são descartadas.

| Versão | Conexão |
|---|---|
| Projeto (este código) | Sua conta do Claude, pelo Claude Code instalado e logado no PC |
| Instalador | Só chave de API: Anthropic, OpenAI, Gemini, OpenRouter ou IA local |

- O módulo da conta (`ai/claude_code.py`) fica **fora do instalador**: a Anthropic não permite que apps
  distribuídos usem o login ou os limites do plano de outras pessoas.
- A chave fica no Gerenciador de Credenciais do Windows, nunca no banco nem no log.
- São enviados os fatos da partida, com nomes trocados e sem SteamIDs. A demo não sai do PC.
- Para testar a versão por chave sem instalar: `$env:CS_ANALYZER_AI='key'` antes de abrir.
- Ao mudar as instruções, aumente `VERSION` em `prompt.py`. Preços e modelos ficam em `providers.py`.

## Instalador para outras pessoas

`powershell -ExecutionPolicy Bypass -File instalador\gerar.ps1` gera
`%LOCALAPPDATA%\cs-analyzer-build\CS-Analyzer-Setup-<versão>.exe`, que não exige Python nem Node.
Precisa do Inno Setup (`winget install --id JRSoftware.InnoSetup -e`). A versão fica em
`backend/cs_analyzer/__init__.py`; aumente-a a cada instalador novo.

O instalador não tem assinatura digital. Com o Controle Inteligente de Aplicativos do Windows ligado,
ele pode ser bloqueado sem opção de continuar; a solução é assinar o instalador.

### Publicar uma versão

1. Descreva a versão em `backend/cs_analyzer/novidades.json` e aumente `__version__`. O campo `repositorio`
   (`usuario/projeto`) diz onde os apps instalados procuram versões novas; o repositório precisa ser público.
2. Rode `instalador\gerar.ps1`, que também cria as notas (`notas-<versão>.md`).
3. Publique: `gh release create v<versão> <instalador.exe> --title <versão> --notes-file <notas.md>`

O app instalado compara a versão dele com as Releases, mostra o aviso e oferece o download. Quem instala é a
pessoa: o arquivo passa pelas verificações do Windows. Rascunhos e pré-lançamentos são ignorados.

## Granadas e treino

O acervo fica no banco local, com os prints. **Treinar** abre o CS2 pela Steam e mostra o comando
`exec cs_analyzer_treino`, que carrega o mapa em um servidor local quando colado no console do menu. Para isso, grava dois
arquivos na pasta `cfg` do jogo: `cs_analyzer_treino.cfg` e `gamemode_casual_server.cfg`, este lido pelo CS2 ao
carregar mapas no modo Casual local. O app apaga os dois quando é aberto com o jogo fechado e nunca substitui arquivos
seus com esses nomes. O mapa não carrega sozinho na abertura porque, assim, o jogador ficava preso no lugar.

## Onde ficam os dados

`%LOCALAPPDATA%\cs-analyzer`: demos (200 a 350 MB cada), banco SQLite, radares e ambiente Python.
Apagar uma demo não apaga a análise já feita, mas impede reprocessá-la quando uma métrica mudar. Em
Configurações dá para manter só as mais recentes; as da pasta do CS2 nunca são apagadas.

Para pedir ajuda, use **Configurações > Copiar diagnóstico**, que não inclui nome, contas nem chaves.

## Como ler os números

- **Lobby**: os outros nove jogadores das mesmas partidas, com os mesmos filtros.
- **O que errei** (em cada partida): fatos sobre a situação de cada morte, sem estatística. São
  sinais do que rever, não um veredito: às vezes a jogada era certa mesmo assim.
- **Dicas** (em Evolução): diferenças para o lobby. "Indício" ainda pode ser acaso. Recortes por
  mapa e lado exigem evidência mais forte.
- **Replay 2D**: clicar em uma rodada nas dicas mostra os 6 segundos antes do lance e pausa nele. As
  posições são gravadas 8 vezes por segundo e interpoladas. O tamanho de fumaças e fogo é aproximado.
- **Metas** (em Evolução): máximo de vezes que um erro pode acontecer por partida. Só contam partidas
  jogadas depois de criar a meta e com 10 rodadas ou mais.
- **Isolado**: aliado mais próximo a 20 m ou mais. **Mesmo lugar**: a até 5 m de outra morte.
- **Morte trocada**: um aliado matou seu algoz em até 5,25 s.
- **Flash**: conta cegueira de 1 s ou mais.
- **Mira** é aproximada: tiros sem alvo visível (prefire, smoke) também contam. "Parado" é até 34%
  da velocidade máxima com o rifle, no primeiro tiro de cada sequência.

## Desenvolvimento

- `backend/`: Python, FastAPI e [awpy](https://github.com/pnxenopoulos/awpy). Testes: `python -m pytest`
  (os de integração usam as demos da pasta `replays` do CS2 e são pulados se não houver).
- `frontend/`: React, Vite, Tailwind 4 e shadcn (componentes em `src/components/ui`; adicione outros com
  `npx shadcn@latest add <nome>`). `npm run dev` usa a API na porta 8730.
- Ao mudar uma métrica, aumente `VERSION` em `backend/cs_analyzer/analysis/run.py`.
- Ao mudar `matchlist.proto`, em `backend/`:
  `python -m grpc_tools.protoc -I. --python_out=. cs_analyzer/steam/matchlist.proto`
- Se uma atualização do CS2 quebrar a leitura, atualize o `awpy` em `backend/requirements.txt`.

## Licença

[MIT](LICENSE). Os componentes de terceiros mantêm as próprias licenças, reunidas no instalador.
