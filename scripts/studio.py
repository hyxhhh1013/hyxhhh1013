#!/usr/bin/env python3
"""
Interactive GitHub Editorial Studio Engine for hyxhhh1013/hyxhhh1013.

Supports:
  1. 9x9 Editorial Gomoku Arena (Visitors ● vs XiaoXuan AI ○) via Issues (`gomoku: E5` / `gomoku: reset`)
  2. Live AI Agent Guestbook powered by https://hyxhhh.site/api/ai/chat via Issues (`ask: ...`)
  3. Live Studio Pulse & Architecture Poll + Reactions via Issues (`vote: a|b|c`, `react: coffee|write|star`)
  4. Scheduled RSS & GitHub Activity Sync (`sync`)
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
ASSETS_DIR = ROOT_DIR / "assets"
README_PATH = ROOT_DIR / "README.md"

REPO_SLUG = os.environ.get("GITHUB_REPOSITORY", "hyxhhh1013/hyxhhh1013")
AI_CHAT_URL = os.environ.get("HYX_AI_CHAT_URL", "https://hyxhhh.site/api/ai/chat")
RSS_URL = os.environ.get("HYX_RSS_URL", "https://hyxhhh.site/rss.xml")
USE_LIVE_BACKEND = os.environ.get("HYX_USE_LIVE_BACKEND", "false").lower() == "true"
LIVE_BACKEND_BASE = os.environ.get("HYX_LIVE_BACKEND_BASE", "https://hyxhhh.site/api/github")

BOARD_SIZE = 9
COLS = "ABCDEFGHI"
UTC8 = timezone(timedelta(hours=8))

POLL_OPTIONS = {
    "a": ("A", "确定性工作流编排", "LangGraph / State Machine"),
    "b": ("B", "强模型自主规划", "ReAct / Multi-Agent"),
    "c": ("C", "混合架构 + HITL 硬闸", "Workflow + Guardrails"),
}

REACTION_META = {
    "coffee": ("☕", "冰美式"),
    "write": ("⚡", "催更笔记"),
    "star": ("✦", "留脚印"),
}


def now_utc8() -> datetime:
    return datetime.now(UTC8)


def load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return json.loads(json.dumps(default))


def save_json(path: Path, data: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def default_gomoku() -> dict[str, Any]:
    board = [[0 for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
    # Start Game #1 with an inviting opening: Visitor opens E5, XiaoXuan responds D4
    board[4][4] = 1  # E5 (Black / Visitors)
    board[3][3] = 2  # D4 (White / XiaoXuan AI)
    return {
        "rev": 1,
        "gameNumber": 1,
        "board": board,
        "status": "playing",  # playing | visitor_win | ai_win | draw
        "winner": None,
        "winningLine": [],
        "moves": [
            {"by": "hyxhhh1013", "side": "visitor", "coord": "E5", "row": 4, "col": 4},
            {"by": "XiaoXuan AI", "side": "ai", "coord": "D4", "row": 3, "col": 3},
        ],
        "scores": {"visitors": 0, "ai": 0, "draws": 0},
        "contributors": ["hyxhhh1013"],
        "updatedAt": now_utc8().strftime("%Y-%m-%d %H:%M UTC+8"),
    }


def default_guestbook() -> dict[str, Any]:
    return {
        "entries": [
            {
                "author": "hyxhhh1013",
                "date": "2026-12-03",
                "question": "小轩，介绍一下这个 GitHub 主页怎么玩？",
                "answer": "欢迎来到奕轩的交互式 GitHub 工作室！你可以在上方 9×9 五子棋盘直接点坐标联手挑战我，在下方一键向我提问（我会实时调用 hyxhhh.site 的大模型接口并把回答上墙），也可以在底部给 AI Agent 架构路线投一票。",
                "issueNumber": None,
            },
            {
                "author": "architect-visitor",
                "date": "2026-12-03",
                "question": "禾书耕文 46 个工具的 LangGraph 怎么治好查重工具空转死循环的？",
                "answer": "核心三板斧：把隐式自由探索收敛为 plan→agent→tools→reflect 显式状态机，给每个工具调用加硬预算与重复参数熔断器，并在大纲与引文落库节点插入检查点与越界引文剥离硬闸。",
                "issueNumber": None,
            },
        ]
    }


def default_studio() -> dict[str, Any]:
    return {
        "rev": 1,
        "poll": {
            "question": "生产级 AI Agent，你更押注哪条架构路线？",
            "a": 18,
            "b": 7,
            "c": 29,
        },
        "reactions": {
            "coffee": 12,
            "write": 9,
            "star": 24,
        },
        "lastCommit": {
            "repo": "hyxhhh1013/Myproject",
            "time": "ACTIVE · CHANGSHA",
        },
        "articles": [
            {
                "title": "我是黄奕轩：大二到大三这大半年的工程流水账（麦芽 GEO · 驻场 FDE · 科研 Agent）",
                "link": "https://hyxhhh.site/writing/who-is-huang-yixuan-ai-agent-fde-builder",
            },
            {
                "title": "Agent 评测体系怎么从零搭起来：结合科研写作与企业经营两个真实项目的复盘",
                "link": "https://hyxhhh.site/writing/agent-eval-system-from-scratch",
            },
            {
                "title": "禾书耕文 RAG 踩坑记录：512 截断、40 秒超时和防乱引用",
                "link": "https://hyxhhh.site/writing/heshu-hybrid-rag-citation-gate",
            },
            {
                "title": "禾书耕文 46 个工具的 LangGraph 编排：怎么治好查重连调 20 次空转",
                "link": "https://hyxhhh.site/writing/langgraph-46-tools-sse-loop",
            },
            {
                "title": "在洋葱教育驻场 15 周：35 个只读经营工具、写库硬闸和巨量 API 踩坑",
                "link": "https://hyxhhh.site/writing/fde-35-readonly-tools-hitl-gate",
            },
        ],
        "syncedAt": now_utc8().strftime("%m-%d %H:%M UTC+8"),
    }


# =============================================================================
# 1. GOMOKU ENGINE (9x9) + SMART AI OPPONENT + EDITORIAL VECTOR BOARD SVG
# =============================================================================


def parse_coord(raw: str) -> tuple[int, int, str] | None:
    token = raw.strip().upper()
    m = re.match(r"^([A-I])\s*([1-9])$", token)
    if m:
        col = COLS.index(m.group(1))
        row = int(m.group(2)) - 1
        return row, col, f"{COLS[col]}{row + 1}"
    m2 = re.match(r"^([1-9])\s*([A-I])$", token)
    if m2:
        row = int(m2.group(1)) - 1
        col = COLS.index(m2.group(2))
        return row, col, f"{COLS[col]}{row + 1}"
    return None


def check_winner(board: list[list[int]], player: int) -> list[list[int]]:
    directions = [(0, 1), (1, 0), (1, 1), (1, -1)]
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            if board[r][c] != player:
                continue
            for dr, dc in directions:
                line = [[r, c]]
                nr, nc = r + dr, c + dc
                while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == player:
                    line.append([nr, nc])
                    nr += dr
                    nc += dc
                if len(line) >= 5:
                    return line[:5]
    return []


def is_board_full(board: list[list[int]]) -> bool:
    return all(cell != 0 for row in board for cell in row)


def score_line(board: list[list[int]], r: int, c: int, dr: int, dc: int, player: int) -> int:
    count = 1
    open_ends = 0

    nr, nc = r + dr, c + dc
    while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == player:
        count += 1
        nr += dr
        nc += dc
    if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == 0:
        open_ends += 1

    nr, nc = r - dr, c - dc
    while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == player:
        count += 1
        nr -= dr
        nc -= dc
    if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == 0:
        open_ends += 1

    if count >= 5:
        return 100_000
    if count == 4:
        return 25_000 if open_ends == 2 else (4_500 if open_ends == 1 else 0)
    if count == 3:
        return 3_800 if open_ends == 2 else (450 if open_ends == 1 else 0)
    if count == 2:
        return 320 if open_ends == 2 else (55 if open_ends == 1 else 0)
    return 18 if open_ends == 2 else 4


def evaluate_cell(board: list[list[int]], r: int, c: int, player: int) -> int:
    total = 0
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        total += score_line(board, r, c, dr, dc, player)
    return total


def choose_ai_move(board: list[list[int]]) -> tuple[int, int] | None:
    empty = [(r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE) if board[r][c] == 0]
    if not empty:
        return None

    # Check immediate AI win or mandatory block first
    for r, c in empty:
        board[r][c] = 2
        if check_winner(board, 2):
            board[r][c] = 0
            return r, c
        board[r][c] = 0

    for r, c in empty:
        board[r][c] = 1
        if check_winner(board, 1):
            board[r][c] = 0
            return r, c
        board[r][c] = 0

    best_score = -1
    best_move = empty[0]
    center = BOARD_SIZE // 2

    for r, c in empty:
        # Favor cells near existing stones
        near = 0
        for rr in range(max(0, r - 2), min(BOARD_SIZE, r + 3)):
            for cc in range(max(0, c - 2), min(BOARD_SIZE, c + 3)):
                if board[rr][cc] != 0:
                    near += 2 if abs(rr - r) <= 1 and abs(cc - c) <= 1 else 1
        if near == 0 and any(cell != 0 for row in board for cell in row):
            continue

        attack = evaluate_cell(board, r, c, 2)
        defense = evaluate_cell(board, r, c, 1)
        center_bonus = max(0, 8 - (abs(r - center) + abs(c - center))) * 6
        score = int(attack * 1.12 + defense * 1.04 + near * 9 + center_bonus)
        if score > best_score:
            best_score = score
            best_move = (r, c)

    return best_move


def get_recommended_moves(board: list[list[int]], limit: int = 8) -> list[str]:
    scored: list[tuple[int, str]] = []
    center = BOARD_SIZE // 2
    has_stones = any(cell != 0 for row in board for cell in row)
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            if board[r][c] != 0:
                continue
            adj = 0
            for rr in range(max(0, r - 1), min(BOARD_SIZE, r + 2)):
                for cc in range(max(0, c - 1), min(BOARD_SIZE, c + 2)):
                    if board[rr][cc] != 0:
                        adj += 1
            if has_stones and adj == 0:
                continue
            tactical = evaluate_cell(board, r, c, 1) + evaluate_cell(board, r, c, 2)
            dist = abs(r - center) + abs(c - center)
            scored.append((tactical * 2 + adj * 40 - dist * 12, f"{COLS[c]}{r + 1}"))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [coord for _, coord in scored[:limit]]


def render_gomoku_svg(state: dict[str, Any], theme: str) -> str:
    is_dark = theme == "dark"
    t = (
        {
            "outer_bg": "#0F0F0E",
            "card_bg": "#151513",
            "board_bg": "#1A1916",
            "border": "rgba(244,242,236,0.15)",
            "soft": "rgba(244,242,236,0.09)",
            "grid": "rgba(210,180,136,0.24)",
            "text": "#F4F2EC",
            "sec": "#C8C5BC",
            "muted": "#9A978E",
            "accent": "#D2B488",
            "black_fill": "#090908",
            "black_stroke": "#8A8273",
            "white_fill": "#F4F2EC",
            "white_stroke": "#B8B2A4",
            "pill_bg": "#21201C",
        }
        if is_dark
        else {
            "outer_bg": "#FAF9F5",
            "card_bg": "#FFFFFF",
            "board_bg": "#F7F4EC",
            "border": "rgba(20,20,19,0.14)",
            "soft": "rgba(20,20,19,0.08)",
            "grid": "rgba(138,111,72,0.34)",
            "text": "#141413",
            "sec": "#5F5E58",
            "muted": "#8E8C84",
            "accent": "#8A6F48",
            "black_fill": "#141413",
            "black_stroke": "#141413",
            "white_fill": "#FFFFFF",
            "white_stroke": "#9C9486",
            "pill_bg": "#F4F1EA",
        }
    )

    board = state["board"]
    moves = state.get("moves", [])
    last_move = moves[-1] if moves else None
    prev_move = moves[-2] if len(moves) >= 2 else None
    winning_set = {(r, c) for r, c in state.get("winningLine", [])}

    # Board geometry on left side
    origin_x = 74
    origin_y = 66
    step = 38  # 8 * 38 = 304 -> spans 74..378

    grid_lines = []
    for i in range(BOARD_SIZE):
        pos_x = origin_x + i * step
        pos_y = origin_y + i * step
        grid_lines.append(
            f'<line x1="{pos_x}" y1="{origin_y}" x2="{pos_x}" y2="{origin_y + (BOARD_SIZE - 1) * step}" stroke="{t["grid"]}" stroke-width="1" />'
        )
        grid_lines.append(
            f'<line x1="{origin_x}" y1="{pos_y}" x2="{origin_x + (BOARD_SIZE - 1) * step}" y2="{pos_y}" stroke="{t["grid"]}" stroke-width="1" />'
        )
        # Coordinate labels
        grid_lines.append(
            f'<text x="{pos_x}" y="{origin_y - 18}" text-anchor="middle" font-size="10.5" font-weight="600" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">{COLS[i]}</text>'
        )
        grid_lines.append(
            f'<text x="{origin_x - 22}" y="{pos_y + 4}" text-anchor="middle" font-size="10.5" font-weight="600" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">{i + 1}</text>'
        )

    # Star points (C3, G3, E5, C7, G7)
    stars = []
    for sr, sc in ((2, 2), (2, 6), (4, 4), (6, 2), (6, 6)):
        sx = origin_x + sc * step
        sy = origin_y + sr * step
        stars.append(f'<circle cx="{sx}" cy="{sy}" r="2.8" fill="{t["accent"]}" opacity="0.7" />')

    # Stones
    stones = []
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            val = board[r][c]
            if val == 0:
                continue
            cx = origin_x + c * step
            cy = origin_y + r * step
            is_last = last_move and last_move["row"] == r and last_move["col"] == c
            is_win = (r, c) in winning_set
            if val == 1:
                stones.append(
                    f'<circle cx="{cx}" cy="{cy + 1.5}" r="14.5" fill="rgba(0,0,0,0.18)" />'
                    f'<circle cx="{cx}" cy="{cy}" r="14" fill="{t["black_fill"]}" stroke="{t["black_stroke"]}" stroke-width="1.35" />'
                    f'<circle cx="{cx - 4}" cy="{cy - 4}" r="3.6" fill="rgba(255,255,255,0.24)" />'
                )
            else:
                stones.append(
                    f'<circle cx="{cx}" cy="{cy + 1.5}" r="14.5" fill="rgba(0,0,0,0.16)" />'
                    f'<circle cx="{cx}" cy="{cy}" r="14" fill="{t["white_fill"]}" stroke="{t["white_stroke"]}" stroke-width="1.2" />'
                )
            if is_win:
                stones.append(
                    f'<circle cx="{cx}" cy="{cy}" r="16.5" fill="none" stroke="#10B981" stroke-width="2" />'
                )
            elif is_last:
                stones.append(
                    f'<circle cx="{cx}" cy="{cy}" r="4.2" fill="{t["accent"]}" />'
                    f'<circle cx="{cx}" cy="{cy}" r="16.5" fill="none" stroke="{t["accent"]}" stroke-width="1.4" stroke-dasharray="3 2" />'
                )

    status = state.get("status", "playing")
    if status == "visitor_win":
        status_dot = "#10B981"
        status_text = "VISITORS WIN · 5-IN-A-ROW!"
    elif status == "ai_win":
        status_dot = t["accent"]
        status_text = "XIAOXUAN AI WINS · REMATCH READY"
    elif status == "draw":
        status_dot = t["muted"]
        status_text = "DRAW · BOARD FULL"
    else:
        status_dot = "#10B981"
        status_text = "YOUR TURN (● BLACK) · CLICK A COORD BELOW"

    scores = state.get("scores", {"visitors": 0, "ai": 0, "draws": 0})
    recent_moves = moves[-4:][::-1]
    move_log_svg = []
    for idx, mv in enumerate(recent_moves):
        y = 224 + idx * 28
        stone_glyph = "●" if mv["side"] == "visitor" else "○"
        who = f"@{mv['by']}" if mv["side"] == "visitor" else "XiaoXuan AI"
        who = who[:18]
        move_num = len(moves) - idx
        move_log_svg.append(
            f'<text x="456" y="{y}" font-size="11.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">#{move_num:02d}</text>'
            f'<text x="490" y="{y}" font-size="12" fill="{t["text"]}">{stone_glyph}  {html.escape(who)}</text>'
            f'<text x="854" y="{y}" text-anchor="end" font-size="12" font-weight="600" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["accent"]}">{html.escape(mv["coord"])}</text>'
        )

    contributors = state.get("contributors", [])[-5:]
    contrib_str = " · ".join(f"@{u}" for u in contributors) if contributors else "Waiting for first challenger"
    if len(contrib_str) > 48:
        contrib_str = contrib_str[:45] + "..."

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="420" viewBox="0 0 900 420" fill="none">
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Microsoft YaHei', sans-serif; }}
  </style>
  <rect x="4" y="4" width="892" height="412" rx="16" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1" />

  <!-- LEFT BOARD SURFACE -->
  <rect x="22" y="22" width="398" height="376" rx="12" fill="{t["board_bg"]}" stroke="{t["soft"]}" stroke-width="1" />
  {''.join(grid_lines)}
  {''.join(stars)}
  {''.join(stones)}

  <!-- RIGHT TELEMETRY PANEL -->
  <circle cx="462" cy="42" r="4" fill="{status_dot}" />
  <text x="474" y="46" font-size="10.5" font-weight="600" letter-spacing="1.4" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["accent"]}">{html.escape(status_text)}</text>

  <text x="456" y="84" font-size="24" font-weight="700" fill="{t["text"]}">全网访客 vs 小轩 AI</text>
  <text x="456" y="106" font-size="12.5" fill="{t["sec"]}">9×9 杂志风五子棋 · 你执黑落一子，小轩 AI 秒回一手白棋</text>

  <!-- SCOREBOARD -->
  <rect x="456" y="124" width="400" height="58" rx="10" fill="{t["pill_bg"]}" stroke="{t["soft"]}" stroke-width="1" />
  <text x="522" y="146" text-anchor="middle" font-size="10" letter-spacing="1.2" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">● VISITORS</text>
  <text x="522" y="170" text-anchor="middle" font-size="20" font-weight="700" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["text"]}">{scores["visitors"]}</text>

  <line x1="590" y1="136" x2="590" y2="170" stroke="{t["soft"]}" stroke-width="1" />
  <text x="656" y="146" text-anchor="middle" font-size="10" letter-spacing="1.2" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">GAME #{state["gameNumber"]:02d}</text>
  <text x="656" y="170" text-anchor="middle" font-size="14" font-weight="600" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["accent"]}">MOVE {len(moves):02d}</text>

  <line x1="722" y1="136" x2="722" y2="170" stroke="{t["soft"]}" stroke-width="1" />
  <text x="789" y="146" text-anchor="middle" font-size="10" letter-spacing="1.2" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">○ XIAOXUAN AI</text>
  <text x="789" y="170" text-anchor="middle" font-size="20" font-weight="700" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["text"]}">{scores["ai"]}</text>

  <!-- RECENT MOVES -->
  <text x="456" y="204" font-size="10" font-weight="600" letter-spacing="1.4" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">RECENT MOVES</text>
  <line x1="456" y1="210" x2="856" y2="210" stroke="{t["soft"]}" stroke-width="1" />
  {''.join(move_log_svg)}

  <!-- CONTRIBUTORS FOOTER -->
  <line x1="456" y1="344" x2="856" y2="344" stroke="{t["soft"]}" stroke-width="1" />
  <text x="456" y="364" font-size="10" letter-spacing="1.2" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["muted"]}">CHALLENGERS IN THIS GAME</text>
  <text x="456" y="384" font-size="11.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{t["sec"]}">{html.escape(contrib_str)}</text>
</svg>
"""


def handle_gomoku_move(coord_text: str, author: str) -> str:
    state = load_json(DATA_DIR / "gomoku.json", default_gomoku())
    token = coord_text.strip().lower()

    if token in ("reset", "new", "restart"):
        scores = state.get("scores", {"visitors": 0, "ai": 0, "draws": 0})
        game_num = state.get("gameNumber", 1) + 1
        rev = state.get("rev", 1) + 1
        board = [[0 for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
        state = {
            "rev": rev,
            "gameNumber": game_num,
            "board": board,
            "status": "playing",
            "winner": None,
            "winningLine": [],
            "moves": [],
            "scores": scores,
            "contributors": [],
            "updatedAt": now_utc8().strftime("%Y-%m-%d %H:%M UTC+8"),
        }
        save_json(DATA_DIR / "gomoku.json", state)
        return f"已由 @{author} 开启 **第 {game_num:02d} 局** 全新 9×9 棋局！快回主页抢占天元 `E5` 吧。"

    if state.get("status") != "playing":
        return "当前棋局已结束！点击主页的「开启新一局 ↺」即可立刻开新局。"

    parsed = parse_coord(coord_text)
    if not parsed:
        return f"坐标 `{coord_text}` 无效，请使用 `A1`–`I9` 格式（例如 `gomoku: E5`）。"

    row, col, coord = parsed
    board = state["board"]
    if board[row][col] != 0:
        return f"坐标 `{coord}` 已经有棋子了，请回到主页换一个空位落子！"

    # Visitor move (Black = 1)
    board[row][col] = 1
    state["moves"].append({"by": author, "side": "visitor", "coord": coord, "row": row, "col": col})
    if author not in state["contributors"]:
        state["contributors"].append(author)

    reply_lines = [f"@{author} 执黑落子 **`{coord}`**！"]

    win_line = check_winner(board, 1)
    if win_line:
        state["status"] = "visitor_win"
        state["winner"] = author
        state["winningLine"] = win_line
        state["scores"]["visitors"] += 1
        reply_lines.append("🎉 **五子连珠！全网访客联队获胜！** 你的名字已永久记录在本局棋盘上。")
    elif is_board_full(board):
        state["status"] = "draw"
        state["scores"]["draws"] += 1
        reply_lines.append("棋盘已满，本局握手言和！")
    else:
        ai_pos = choose_ai_move(board)
        if ai_pos:
            ar, ac = ai_pos
            ai_coord = f"{COLS[ac]}{ar + 1}"
            board[ar][ac] = 2
            state["moves"].append(
                {"by": "XiaoXuan AI", "side": "ai", "coord": ai_coord, "row": ar, "col": ac}
            )
            ai_win = check_winner(board, 2)
            if ai_win:
                state["status"] = "ai_win"
                state["winner"] = "XiaoXuan AI"
                state["winningLine"] = ai_win
                state["scores"]["ai"] += 1
                reply_lines.append(f"小轩 AI 应对 **`{ai_coord}`** —— **五子连珠，小轩险胜一局！** 欢迎点击「开启新一局」复仇。")
            elif is_board_full(board):
                state["status"] = "draw"
                state["scores"]["draws"] += 1
                reply_lines.append(f"小轩 AI 应对 **`{ai_coord}`**，棋盘已满，本局平局！")
            else:
                reply_lines.append(f"小轩 AI 思考片刻，执白应对 **`{ai_coord}`**。主页棋盘已刷新，欢迎继续出招！")

    state["rev"] = state.get("rev", 1) + 1
    state["updatedAt"] = now_utc8().strftime("%Y-%m-%d %H:%M UTC+8")
    save_json(DATA_DIR / "gomoku.json", state)
    return "\n\n".join(reply_lines)


# =============================================================================
# 2. ASK XIAOXUAN AI AGENT GUESTBOOK (Calls https://hyxhhh.site/api/ai/chat)
# =============================================================================


def call_xiaoxuan_ai(question: str) -> str:
    payload = json.dumps(
        {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "以下是一位访客在黄奕轩的 GitHub 主页向你提出的问题，"
                        "请以小轩 AI 副驾驶身份给出真诚、有工程细节、简洁友好的中文回复（控制在 160 字以内，不要使用一级标题）：\n\n"
                        + question[:400]
                    ),
                }
            ],
            "persona": "architect",
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        AI_CHAT_URL,
        data=payload,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "hyxhhh1013-github-studio/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            msg = str(data.get("message") or "").strip()
            if msg:
                return msg
    except Exception as exc:
        print(f"[warn] AI chat call failed: {exc}", file=sys.stderr)

    return (
        "收到你的提问！我是小轩 AI 副驾驶（hyxhhh.site）。当前上游模型瞬时波动，"
        "你可以前往 https://hyxhhh.site 直接体验完整版 12 工具 Page-Aware 副驾驶，或邮件联系 hyxhhh1013@gmail.com。"
    )


def sanitize_inline_md(text: str, max_len: int = 180) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = cleaned.replace("|", "｜").replace("<", "&lt;").replace(">", "&gt;")
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def handle_ask_xiaoxuan(question: str, author: str, issue_number: int | None) -> str:
    q = question.strip()
    if not q:
        return "请在 Issue 标题 `ask:` 后写上你想问小轩的问题，例如 `ask: 禾书耕文怎么防幻觉引用？`。"

    full_reply = call_xiaoxuan_ai(q)
    gb = load_json(DATA_DIR / "guestbook.json", default_guestbook())
    entries = gb.get("entries", [])
    entries.insert(
        0,
        {
            "author": author,
            "date": now_utc8().strftime("%Y-%m-%d"),
            "question": sanitize_inline_md(q, 90),
            "answer": sanitize_inline_md(full_reply, 175),
            "issueNumber": issue_number,
        },
    )
    gb["entries"] = entries[:4]
    save_json(DATA_DIR / "guestbook.json", gb)
    return (
        f"### 小轩 AI 副驾驶回复 @{author}\n\n"
        f"{full_reply}\n\n"
        f"---\n"
        f"> 这段问答已自动同步至 [hyxhhh1013 主页](https://github.com/{REPO_SLUG}) · 完整版副驾驶位于 [hyxhhh.site](https://hyxhhh.site)"
    )


# =============================================================================
# 3. LIVE STUDIO PULSE & ARCHITECTURE POLL + RSS SYNC
# =============================================================================


def handle_vote(option: str, author: str) -> str:
    opt = option.strip().lower()
    if opt not in POLL_OPTIONS:
        return "无效选项，请使用 `vote: a`、`vote: b` 或 `vote: c`。"
    studio = load_json(DATA_DIR / "studio.json", default_studio())
    studio["poll"][opt] = int(studio["poll"].get(opt, 0)) + 1
    studio["rev"] = int(studio.get("rev", 1)) + 1
    studio["syncedAt"] = now_utc8().strftime("%m-%d %H:%M UTC+8")
    save_json(DATA_DIR / "studio.json", studio)
    code, label, _ = POLL_OPTIONS[opt]
    return f"感谢 @{author}！已将你的一票计入 **{code} · {label}**，主页实时统计图已更新。"


def handle_reaction(kind: str, author: str) -> str:
    k = kind.strip().lower()
    if k not in REACTION_META:
        return "无效信号，请使用 `react: coffee`、`react: write` 或 `react: star`。"
    studio = load_json(DATA_DIR / "studio.json", default_studio())
    studio["reactions"][k] = int(studio["reactions"].get(k, 0)) + 1
    studio["rev"] = int(studio.get("rev", 1)) + 1
    studio["syncedAt"] = now_utc8().strftime("%m-%d %H:%M UTC+8")
    save_json(DATA_DIR / "studio.json", studio)
    sym, label = REACTION_META[k]
    return f"{sym} 感谢 @{author} 送出的「{label}」！计数已 +1 并刷新到主页。"


def sync_rss_and_activity() -> None:
    studio = load_json(DATA_DIR / "studio.json", default_studio())
    # 1. Fetch RSS from hyxhhh.site
    try:
        req = urllib.request.Request(RSS_URL, headers={"User-Agent": "hyxhhh1013-github-studio/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        articles = []
        for item in root.findall(".//item")[:5]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if title and link:
                articles.append({"title": title, "link": link})
        if articles:
            studio["articles"] = articles
    except Exception as exc:
        print(f"[warn] RSS sync skipped: {exc}", file=sys.stderr)

    # 2. Fetch latest public GitHub push event
    try:
        headers = {"User-Agent": "hyxhhh1013-github-studio/1.0"}
        gh_token = os.environ.get("GITHUB_TOKEN")
        if gh_token:
            headers["Authorization"] = f"Bearer {gh_token}"
        req = urllib.request.Request("https://api.github.com/users/hyxhhh1013/events/public?per_page=10", headers=headers)
        with urllib.request.urlopen(req, timeout=12) as resp:
            events = json.loads(resp.read().decode("utf-8"))
        for ev in events:
            if ev.get("type") == "PushEvent":
                repo_name = ev.get("repo", {}).get("name", "hyxhhh1013/Myproject")
                created = ev.get("created_at", "")
                if created:
                    dt = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(UTC8)
                    time_str = dt.strftime("%m-%d %H:%M UTC+8")
                else:
                    time_str = now_utc8().strftime("%m-%d %H:%M UTC+8")
                studio["lastCommit"] = {"repo": repo_name, "time": time_str}
                break
    except Exception as exc:
        print(f"[warn] GitHub events sync skipped: {exc}", file=sys.stderr)

    studio["rev"] = int(studio.get("rev", 1)) + 1
    studio["syncedAt"] = now_utc8().strftime("%m-%d %H:%M UTC+8")
    save_json(DATA_DIR / "studio.json", studio)


def render_pulse_svg(studio: dict[str, Any], theme: str) -> str:
    is_dark = theme == "dark"
    c = (
        {
            "bg": "#151513",
            "sub": "#1C1C19",
            "border": "rgba(244,242,236,0.15)",
            "soft": "rgba(244,242,236,0.09)",
            "text": "#F4F2EC",
            "sec": "#C8C5BC",
            "muted": "#9A978E",
            "accent": "#D2B488",
            "track": "#252420",
        }
        if is_dark
        else {
            "bg": "#FFFFFF",
            "sub": "#FAF9F5",
            "border": "rgba(20,20,19,0.14)",
            "soft": "rgba(20,20,19,0.08)",
            "text": "#141413",
            "sec": "#5F5E58",
            "muted": "#8E8C84",
            "accent": "#8A6F48",
            "track": "#EFECE6",
        }
    )

    poll = studio["poll"]
    reacts = studio["reactions"]
    total = max(1, int(poll["a"]) + int(poll["b"]) + int(poll["c"]))
    bar_w = 374
    bars = []
    for idx, key in enumerate(("a", "b", "c")):
        code, label, sub = POLL_OPTIONS[key]
        cnt = int(poll[key])
        pct = round(cnt * 100 / total)
        fill_w = max(6, round(bar_w * pct / 100))
        y = 78 + idx * 48
        bars.append(
            f'<text x="486" y="{y}" font-size="12.5" font-weight="600" fill="{c["text"]}">{code} · {html.escape(label)}</text>'
            f'<text x="860" y="{y}" text-anchor="end" font-size="11.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["accent"]}">{cnt} · {pct}%</text>'
            f'<rect x="486" y="{y + 10}" width="{bar_w}" height="7" rx="3.5" fill="{c["track"]}" />'
            f'<rect x="486" y="{y + 10}" width="{fill_w}" height="7" rx="3.5" fill="{c["accent"]}" opacity="{"1" if idx == 2 else "0.78"}" />'
        )

    last_commit = studio.get("lastCommit", {})
    repo_short = str(last_commit.get("repo", "hyxhhh1013/Myproject"))
    commit_time = str(last_commit.get("time", studio.get("syncedAt", "")))
    latest_art = (studio.get("articles") or [{}])[0].get("title", "Agent 评测体系怎么从零搭起来")
    if len(latest_art) > 23:
        latest_art = latest_art[:22] + "…"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="248" viewBox="0 0 900 248" fill="none">
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Microsoft YaHei', sans-serif; }}
  </style>
  <rect x="4" y="4" width="892" height="240" rx="14" fill="{c["bg"]}" stroke="{c["border"]}" stroke-width="1" />
  <rect x="4" y="4" width="444" height="240" rx="14" fill="{c["sub"]}" />
  <line x1="448" y1="22" x2="448" y2="226" stroke="{c["soft"]}" stroke-width="1" />

  <!-- LEFT: LIVE STUDIO PULSE -->
  <circle cx="32" cy="34" r="4" fill="#10B981" />
  <text x="44" y="38" font-size="10.5" font-weight="600" letter-spacing="1.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["accent"]}">LIVE STUDIO PULSE · HYXHHH.SITE</text>

  <text x="28" y="68" font-size="10" font-family="ui-monospace,Menlo,Consolas,monospace" letter-spacing="1.2" fill="{c["muted"]}">LATEST GITHUB ACTIVITY</text>
  <text x="28" y="89" font-size="13.5" font-weight="600" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["text"]}">{html.escape(repo_short)}</text>
  <text x="28" y="106" font-size="11" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["muted"]}">{html.escape(commit_time)} · CHANGSHA UTC+8</text>

  <line x1="28" y1="122" x2="420" y2="122" stroke="{c["soft"]}" stroke-width="1" />
  <text x="28" y="142" font-size="10" font-family="ui-monospace,Menlo,Consolas,monospace" letter-spacing="1.2" fill="{c["muted"]}">LATEST FIELD NOTE (RSS SYNCED)</text>
  <text x="28" y="162" font-size="13" font-weight="500" fill="{c["sec"]}">{html.escape(latest_art)}</text>

  <line x1="28" y1="180" x2="420" y2="180" stroke="{c["soft"]}" stroke-width="1" />
  <text x="28" y="200" font-size="10" font-family="ui-monospace,Menlo,Consolas,monospace" letter-spacing="1.2" fill="{c["muted"]}">VISITOR SIGNALS</text>
  <text x="28" y="222" font-size="12.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["text"]}">☕ 冰美式 {reacts["coffee"]}   ·   ⚡ 催更 {reacts["write"]}   ·   ✦ 脚印 {reacts["star"]}</text>

  <!-- RIGHT: ARCHITECTURE POLL -->
  <text x="486" y="38" font-size="10.5" font-weight="600" letter-spacing="1.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["accent"]}">ARCHITECTURE POLL · {total} VOTES</text>
  <text x="486" y="58" font-size="13.5" font-weight="600" fill="{c["sec"]}">{html.escape(poll["question"])}</text>
  {''.join(bars)}
  <text x="486" y="226" font-size="10.5" font-family="ui-monospace,Menlo,Consolas,monospace" fill="{c["muted"]}">CLICK BELOW TO VOTE OR SEND A SIGNAL · SYNCED {html.escape(studio.get("syncedAt", ""))}</text>
</svg>
"""


# =============================================================================
# 4. REBUILD ASSETS + UNIFIED README.md
# =============================================================================


def issue_url(title: str, body: str) -> str:
    q = urllib.parse.urlencode({"title": title, "body": body})
    return f"https://github.com/{REPO_SLUG}/issues/new?{q}"


def write_versioned_svg(prefix: str, rev: int, light_svg: str, dark_svg: str) -> tuple[str, str]:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    # Remove old revision files to avoid bloat & force GitHub Camo cache refresh
    for old in ASSETS_DIR.glob(f"{prefix}-r*-*.svg"):
        old.unlink(missing_ok=True)
    light_name = f"{prefix}-r{rev}-light.svg"
    dark_name = f"{prefix}-r{rev}-dark.svg"
    (ASSETS_DIR / light_name).write_text(light_svg, encoding="utf-8")
    (ASSETS_DIR / dark_name).write_text(dark_svg, encoding="utf-8")
    return f"./assets/{light_name}", f"./assets/{dark_name}"


def build_gomoku_matrix_md(gomoku: dict[str, Any]) -> str:
    board = gomoku["board"]
    is_playing = gomoku.get("status") == "playing"
    header = "|   | " + " | ".join(COLS) + " |\n"
    sep = "|:---:|" + ":---:|" * BOARD_SIZE + "\n"
    rows = []
    for r in range(BOARD_SIZE):
        cells = []
        for c in range(BOARD_SIZE):
            val = board[r][c]
            coord = f"{COLS[c]}{r + 1}"
            if val == 1:
                cells.append("●")
            elif val == 2:
                cells.append("○")
            elif is_playing:
                url = issue_url(
                    f"gomoku: {coord}",
                    f"点击下方 Create / Submit 按钮即可在 **{coord}** 落下一枚黑子（●），约 10 秒后主页棋盘会自动刷新，小轩 AI 会立刻执白迎战！",
                )
                cells.append(f"[`{coord}`]({url})")
            else:
                cells.append("·")
        rows.append(f"| **{r + 1}** | " + " | ".join(cells) + " |")
    return header + sep + "\n".join(rows)


def rebuild_all() -> None:
    gomoku = load_json(DATA_DIR / "gomoku.json", default_gomoku())
    guestbook = load_json(DATA_DIR / "guestbook.json", default_guestbook())
    studio = load_json(DATA_DIR / "studio.json", default_studio())

    save_json(DATA_DIR / "gomoku.json", gomoku)
    save_json(DATA_DIR / "guestbook.json", guestbook)
    save_json(DATA_DIR / "studio.json", studio)

    g_light, g_dark = write_versioned_svg(
        "gomoku",
        int(gomoku.get("rev", 1)),
        render_gomoku_svg(gomoku, "light"),
        render_gomoku_svg(gomoku, "dark"),
    )

    p_light, p_dark = write_versioned_svg(
        "pulse",
        int(studio.get("rev", 1)),
        render_pulse_svg(studio, "light"),
        render_pulse_svg(studio, "dark"),
    )

    # Quick move buttons (pure HTML so GitHub renders cleanly inside <p align="center">)
    reset_url = html.escape(
        issue_url("gomoku: reset", "点击下方提交按钮即可重置 9×9 棋盘并开启新一局。"),
        quote=True,
    )
    if gomoku.get("status") == "playing":
        rec_coords = get_recommended_moves(gomoku["board"], limit=8)
        quick_links = " &nbsp; ".join(
            f'<a href="{html.escape(issue_url(f"gomoku: {coord}", f"点击下方提交按钮即可在 **{coord}** 落黑子，小轩 AI 将自动迎战！"), quote=True)}"><code>{coord}</code></a>'
            for coord in rec_coords
        )
        gomoku_controls = (
            f'<strong>推荐落子点（点击即落子）</strong>：{quick_links} &nbsp;·&nbsp; '
            f'<a href="{reset_url}"><code>开启新一局 ↺</code></a>'
        )
    else:
        gomoku_controls = f'<strong>本局已结束</strong>：<a href="{reset_url}"><code>点击开启新一局 ↺</code></a>'

    # Ask XiaoXuan Q&A entries
    qa_blocks = []
    for entry in guestbook.get("entries", [])[:3]:
        author = entry.get("author", "visitor")
        date_str = entry.get("date", "")
        q = entry.get("question", "")
        a = entry.get("answer", "")
        issue_no = entry.get("issueNumber")
        ref = f" · [#{issue_no}](https://github.com/{REPO_SLUG}/issues/{issue_no})" if issue_no else ""
        qa_blocks.append(
            f"> **`@{author}`** `{date_str}`{ref}：**{q}**\n"
            f">\n"
            f"> **小轩 AI**：{a}"
        )
    qa_section = "\n\n".join(qa_blocks)

    ask_arch = issue_url("ask: 禾书耕文 46 个工具怎么防死循环？", "点击下方提交按钮即可触发小轩 AI 实时回复并同步到主页！")
    ask_fde = issue_url("ask: 驻场做经营 Agent 时写库硬闸怎么设计？", "点击下方提交按钮即可触发小轩 AI 实时回复并同步到主页！")
    ask_geo = issue_url("ask: 麦芽 GEO 适配 6 大 AI 平台怎么抗限流？", "点击下方提交按钮即可触发小轩 AI 实时回复并同步到主页！")
    ask_custom = issue_url("ask: ", "把你的问题写在上面的标题 `ask: ` 后面，点击提交，小轩 AI 会在 15 秒内回复并同步到主页！")

    # Poll & Reaction links (GitHub Issues by default; zero-login hyxhhh.site backend when enabled)
    if USE_LIVE_BACKEND:
        pulse_dark_src = f"{LIVE_BACKEND_BASE}/pulse.svg?theme=dark"
        pulse_light_src = f"{LIVE_BACKEND_BASE}/pulse.svg?theme=light"
        vote_a = f"{LIVE_BACKEND_BASE}/vote?option=a"
        vote_b = f"{LIVE_BACKEND_BASE}/vote?option=b"
        vote_c = f"{LIVE_BACKEND_BASE}/vote?option=c"
        react_coffee = f"{LIVE_BACKEND_BASE}/react?kind=coffee"
        react_write = f"{LIVE_BACKEND_BASE}/react?kind=write"
        react_star = f"{LIVE_BACKEND_BASE}/react?kind=star"
    else:
        pulse_dark_src = p_dark
        pulse_light_src = p_light
        vote_a = issue_url("vote: a", "点击提交即可为 **A · 确定性工作流编排** 投出一票！")
        vote_b = issue_url("vote: b", "点击提交即可为 **B · 强模型自主规划** 投出一票！")
        vote_c = issue_url("vote: c", "点击提交即可为 **C · 混合架构 + HITL 硬闸** 投出一票！")
        react_coffee = issue_url("react: coffee", "点击提交即可给奕轩投喂一杯 ☕ 冰美式！")
        react_write = issue_url("react: write", "点击提交即可发送 ⚡ 催更工程笔记信号！")
        react_star = issue_url("react: star", "点击提交即可在主页 ✦ 留下你的脚印！")

    # RSS Writing links
    article_lines = "\n".join(
        f"- `{idx:02d}` &nbsp; [{item['title']}]({item['link']}) `↗`"
        for idx, item in enumerate(studio.get("articles", [])[:5], start=1)
    )

    readme = f"""<p align="center">
  <a href="https://hyxhhh.site">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/masthead-dark.png" />
      <source media="(prefers-color-scheme: light)" srcset="./assets/masthead-light.png" />
      <img alt="黄奕轩 · 奕轩.Dev — Interactive Editorial Studio" src="./assets/masthead-light.png" width="100%" />
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://hyxhhh.site"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/nav-site-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/nav-site-light.png" /><img alt="个人门户 hyxhhh.site" src="./assets/nav-site-light.png" height="34" /></picture></a>
  <a href="https://hyxhhh.site/writing"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/nav-writing-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/nav-writing-light.png" /><img alt="工程笔记 Writing" src="./assets/nav-writing-light.png" height="34" /></picture></a>
  <a href="https://hyxhhh.site/resume"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/nav-resume-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/nav-resume-light.png" /><img alt="在线简历 CV" src="./assets/nav-resume-light.png" height="34" /></picture></a>
  <a href="https://hyxhhh.site/rss.xml"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/nav-rss-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/nav-rss-light.png" /><img alt="RSS Feed" src="./assets/nav-rss-light.png" height="34" /></picture></a>
  <a href="mailto:hyxhhh1013@gmail.com"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/nav-email-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/nav-email-light.png" /><img alt="Email hyxhhh1013@gmail.com" src="./assets/nav-email-light.png" height="34" /></picture></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/section-gomoku-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/section-gomoku-light.png" />
    <img alt="01 // 与小轩 AI 下盘五子棋" src="./assets/section-gomoku-light.png" width="100%" />
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="{g_dark}" />
    <source media="(prefers-color-scheme: light)" srcset="{g_light}" />
    <img alt="9x9 Editorial Gomoku Arena" src="{g_light}" width="100%" />
  </picture>
</p>

<p align="center">
  {gomoku_controls}
</p>

<details>
<summary><code>9×9 GRID</code> &nbsp; 展开完整棋盘坐标（点击任意空位立即落子）</summary>

<br />

{build_gomoku_matrix_md(gomoku)}

</details>

<br />

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/section-ask-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/section-ask-light.png" />
    <img alt="02 // 直接向 AI 副驾驶「小轩」提问" src="./assets/section-ask-light.png" width="100%" />
  </picture>
</p>

{qa_section}

<p align="center">
  <a href="{ask_arch}"><code>问架构：46 工具防死循环 ↗</code></a> &nbsp;·&nbsp;
  <a href="{ask_fde}"><code>问 FDE：写库硬闸设计 ↗</code></a> &nbsp;·&nbsp;
  <a href="{ask_geo}"><code>问 GEO：6 平台抗风控 ↗</code></a> &nbsp;·&nbsp;
  <a href="{ask_custom}"><code>向小轩随便提问 / 留言 ↗</code></a>
</p>

<br />

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/section-pulse-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/section-pulse-light.png" />
    <img alt="03 // 实时动态与工程路线投票" src="./assets/section-pulse-light.png" width="100%" />
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="{pulse_dark_src}" />
    <source media="(prefers-color-scheme: light)" srcset="{pulse_light_src}" />
    <img alt="Live Studio Pulse & Architecture Poll" src="{pulse_light_src}" width="100%" />
  </picture>
</p>

<p align="center">
  <strong>投票</strong>：<a href="{vote_a}"><code>A · 工作流编排</code></a> · <a href="{vote_b}"><code>B · 自主规划</code></a> · <a href="{vote_c}"><code>C · 混合 + HITL</code></a> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>信号</strong>：<a href="{react_coffee}"><code>☕ 冰美式</code></a> · <a href="{react_write}"><code>⚡ 催更</code></a> · <a href="{react_star}"><code>✦ 留脚印</code></a>
</p>

<br />

<details>
<summary><code>04 // ARCHIVE</code> &nbsp; 展开查看代表工程卡片（6）与最新工程笔记（5）</summary>

<br />

<p align="center">
  <a href="https://github.com/hyxhhh1013/AI-assisted-writing-system-for-agricultural-research"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/card-heshu-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/card-heshu-light.png" /><img alt="禾书耕文 · 科研论文写作系统" src="./assets/card-heshu-light.png" width="49.8%" /></picture></a><a href="https://hyxhhh.site/resume"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/card-maiya-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/card-maiya-light.png" /><img alt="麦芽 GEO · 跨平台桌面采集端" src="./assets/card-maiya-light.png" width="49.8%" /></picture></a>
</p>

<p align="center">
  <a href="https://hyxhhh.site/writing/fde-35-readonly-tools-hitl-gate"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/card-onion-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/card-onion-light.png" /><img alt="洋葱教育 · AI 经营 Agent 与中台" src="./assets/card-onion-light.png" width="49.8%" /></picture></a><a href="https://github.com/hyxhhh1013/Myproject"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/card-portal-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/card-portal-light.png" /><img alt="奕轩.Dev · 全栈个人门户" src="./assets/card-portal-light.png" width="49.8%" /></picture></a>
</p>

<p align="center">
  <a href="https://github.com/hyxhhh1013/dream-topology"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/card-dreamtop-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/card-dreamtop-light.png" /><img alt="梦境拓扑 · DreamTop" src="./assets/card-dreamtop-light.png" width="49.8%" /></picture></a><a href="https://github.com/hyxhhh1013/Outbounds"><picture><source media="(prefers-color-scheme: dark)" srcset="./assets/card-outbounds-dark.png" /><source media="(prefers-color-scheme: light)" srcset="./assets/card-outbounds-light.png" /><img alt="界外 Outbounds & 饭定了" src="./assets/card-outbounds-light.png" width="49.8%" /></picture></a>
</p>

**最新工程笔记（自动同步自 [hyxhhh.site/writing](https://hyxhhh.site/writing)）**

{article_lines}

</details>

<br />

<p align="center">
  <a href="https://hyxhhh.site">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./assets/footer-dark.png" />
      <source media="(prefers-color-scheme: light)" srcset="./assets/footer-light.png" />
      <img alt="Core Stack & Colophon" src="./assets/footer-light.png" width="100%" />
    </picture>
  </a>
</p>
"""
    README_PATH.write_text(readme, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="hyxhhh1013 Interactive GitHub Studio")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("render", help="Render SVGs and rebuild README.md from current data")
    sub.add_parser("sync", help="Sync RSS + GitHub activity and rebuild README.md")

    p_issue = sub.add_parser("issue", help="Process an interactive GitHub Issue command")
    p_issue.add_argument("--title", required=True)
    p_issue.add_argument("--body", default="")
    p_issue.add_argument("--author", required=True)
    p_issue.add_argument("--number", type=int, default=None)
    p_issue.add_argument("--reply-file", default="")

    args = parser.parse_args()

    if args.cmd == "render":
        rebuild_all()
        print("Rendered SVGs and rebuilt README.md.")
        return

    if args.cmd == "sync":
        sync_rss_and_activity()
        rebuild_all()
        print("Synced RSS + GitHub activity and rebuilt README.md.")
        return

    if args.cmd == "issue":
        title = args.title.strip()
        m = re.match(r"^(gomoku|ask|vote|react)\s*[:：]\s*(.*)$", title, flags=re.I)
        if not m:
            print("Not an interactive studio command; skipping.")
            return

        action = m.group(1).lower()
        payload = m.group(2).strip()
        if action == "ask" and not payload and args.body.strip():
            payload = args.body.strip().splitlines()[0]

        if action == "gomoku":
            reply = handle_gomoku_move(payload, args.author)
        elif action == "ask":
            reply = handle_ask_xiaoxuan(payload, args.author, args.number)
        elif action == "vote":
            reply = handle_vote(payload, args.author)
        elif action == "react":
            reply = handle_reaction(payload, args.author)
        else:
            return

        rebuild_all()
        if args.reply_file:
            Path(args.reply_file).write_text(reply, encoding="utf-8")
        print(reply)


if __name__ == "__main__":
    main()
