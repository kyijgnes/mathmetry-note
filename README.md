# 손풀이 노트 (mathmetry-note)

수학 해설지(`.hwpx`)를 손글씨 풀이 노트(`.goodnotes` · PDF)로 만드는 MCP 서버입니다.
Claude 가 해설을 읽고 손으로 정리하듯 풀이 대본을 쓰면, 이 서버가 손글씨로 조판합니다.

![예시 노트](예시/예시%20노트%203쪽.png)

위 그림은 [예시 해설지](예시/예시%20해설지.hwpx)와 [예시 문제지](예시/예시%20문제지.hwpx)로 만든 것입니다.

## 필요한 것

- Claude Desktop 또는 Claude Code. 풀이 대본은 대화하는 Claude 가 쓰므로 그 구독의 사용량을 씁니다. API 키는 필요 없습니다.
- 해설지와 문제지 `.hwpx` 파일. 「한글」 프로그램은 없어도 됩니다.
- 처음 설치할 때 인터넷 연결.

## 설치

### Claude Desktop

1. [Releases](https://github.com/kyijgnes/mathmetry-note/releases) 에서 `mathmetry-note.mcpb` 를 받습니다.
2. 받은 파일을 더블클릭하고 설치를 누릅니다. 안 열리면 Claude Desktop 의 설정, 확장 프로그램 화면에 파일을 끌어 놓습니다.

파이썬은 따로 깔지 않아도 됩니다.

### Claude Code

1. [uv](https://docs.astral.sh/uv/getting-started/installation/) 를 깝니다. 윈도우는 터미널에서 다음 줄을 실행합니다.

   ```
   winget install astral-sh.uv
   ```

2. 터미널을 새로 열고 서버를 미리 받아 둡니다. `mathmetry-note 0.1.1` 이 나오면 된 것입니다.

   ```
   uvx --from git+https://github.com/kyijgnes/mathmetry-note mathmetry-note --version
   ```

3. Claude Code 에 등록합니다.

   ```
   claude mcp add --scope user mathmetry-note -- uvx --from git+https://github.com/kyijgnes/mathmetry-note mathmetry-note
   ```

2번에는 [git](https://git-scm.com/downloads) 이 필요합니다. git 없이 쓰려면 저장소를 ZIP 으로 받아 푼 뒤, 2번과 3번의 `git+https://…` 자리에 푼 폴더의 경로를 따옴표로 묶어 넣습니다.

## 쓰는 법

새 대화에서 파일 경로를 알려 주고 말로 시킵니다.

> `C:\자료\3단원 해설.hwpx` 로 손풀이 노트 만들어 줘. 문제지는 `C:\자료\3단원 문제.hwpx` 야.

이어서 고칠 수도 있습니다. 말한 문항만 다시 씁니다.

- 「5번 설명을 더 자세히 해 줘」
- 「3번 그래프는 빼 줘」
- 「1번부터 10번까지만 만들어 줘」

결과는 `내 문서\Mathmetry MCP\결과` 에 저장됩니다. 다른 곳에 두려면 대화에서 폴더를 말하면 됩니다.
문항이 많으면 사용량도 그만큼 듭니다. 처음에는 몇 문항만 만들어 보세요.

### 파일 준비

- 문항마다 `1.` `2.` 처럼 번호로 시작해야 합니다. 해설지와 문제지의 번호가 같아야 합니다.
- 수식은 한글 수식 편집기로 넣은 것이어야 합니다. 그림으로 붙인 수식은 읽지 못합니다.
- 해설지에 문제가 같이 들어 있으면 문제지는 없어도 됩니다.

## 안 되는 것

- `.hwp` 와 PDF 는 받지 않습니다. `.hwp` 는 한글에서 `.hwpx` 로 저장해 넣으세요.
- 해설 없이 문제만으로 풀이를 만들지 않습니다.
- 해설지에 든 그림은 다시 그리지 않고 원본 그대로 넣습니다.
- 글씨체는 하나입니다.
- Claude 가 쓴 설명은 틀릴 수 있습니다. 나눠 주기 전에 노트를 직접 확인하세요.

## 되는 PC

| 환경 | 확인 |
|---|---|
| 윈도우 11 | 예시로 끝까지 확인함 |
| 한글이 없는 윈도우 | 한글을 부르는 코드가 없음. 한글이 없는 PC 에서 직접 확인하지는 못함 |
| 맥 · 리눅스 | 윈도우에만 있는 기능은 쓰지 않음. 직접 확인하지는 못함 |

## 자료가 가는 곳

서버는 인터넷에 접속하지 않습니다. 파일은 이 PC 에서만 읽고 `내 문서\Mathmetry MCP` 에 저장합니다.
다만 해설과 문제의 글은 대본을 쓰는 Claude 에게 대화 내용으로 전달됩니다.

## 설정

| 환경 변수 | 하는 일 |
|---|---|
| `MATHMETRY_MCP_ROOT` | 작업 자료와 결과를 둘 폴더. 기본 `내 문서\Mathmetry MCP` |
| `MATHMETRY_WOBBLE` | 글씨 흔들림. `반듯하게` · `보통` · `자유롭게` |

## 웹 도구

`웹도구/` 는 같은 엔진을 브라우저에서 쓰게 만든 도구입니다. 링크를 받은 사람이 해설지를 올리면 내 윈도우 PC 가 변환해 노트를 돌려줍니다.
클라우드플레어 워커와 PC 일꾼으로 돌고, MCP 서버와 달리 Claude API 를 부르므로 따로 만든 중계 서버가 필요합니다.
돌리는 법은 [웹도구/README.md](웹도구/README.md) 에 있습니다. 아래의 「자료가 가는 곳」과 「안 되는 것」은 MCP 서버 이야기입니다.

## 라이선스

[AGPL-3.0](LICENSE) 이상입니다. 따로 받는 꾸러미의 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md) 에 있습니다.
해설지와 문제지의 저작권은 원래 주인에게 있습니다. 만든 노트를 나눠 줄 때는 그 권리를 확인하세요.
