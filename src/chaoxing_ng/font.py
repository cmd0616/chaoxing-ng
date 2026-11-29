"""
Chaoxing encrypted-font decoding.

Derived from Samueli924/chaoxing (GPL-3.0):
https://github.com/Samueli924/chaoxing

The font map table in resources/font_map_table.json is used verbatim from
the upstream project's resource/font_map_table.json. This module keeps the
same GPL-3.0 license and adds typing, local resource loading, and stricter
font loading.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup
from fontTools.ttLib import TTFont

KX_RADICALS_TAB = str.maketrans(
    "⼀⼁⼂⼃⼄⼅⼆⼇⼈⼉⼊⼋⼌⼍⼎⼏⼐⼑⼒⼓⼔⼕⼖⼗⼘⼙⼚⼛⼜⼝⼞⼟⼠⼡⼢⼣⼤⼥⼦⼧⼨⼩⼪⼫⼬⼭⼮⼯⼰⼱⼲⼳⼴⼵⼶⼷⼸⼹⼺⼻⼼⼽⼾⼿⽀⽁⽂⽃⽄⽅⽆⽇⽈⽉⽊⽋⽌⽍⽎⽏⽐⽑⽒⽓⽔⽕⽖⽗⽘⽙⽚⽛⽜⽝⽞⽟⽠⽡⽢⽣⽤⽥⽦⽧⽨⽩⽪⽫⽬⽭⽮⽯⽰⽱⽲⽳⽴⽵⽶⽷⽸⽹⽺⽻⽼⽽⽾⽿⾀⾁⾂⾃⾄⾅⾆⾇⾈⾉⾊⾋⾌⾍⾎⾏⾐⾑⾒⾓⾔⾕⾖⾗⾘⾙⾚⾛⾜⾝⾞⾟⾠⾡⾢⾣⾤⾥⾦⾧⾨⾩⾪⾫⾬⾭⾮⾯⾰⾱⾲⾳⾴⾵⾶⾷⾸⾹⾺⾻⾼髙⾽⾾⾿⿀⿁⿂⿃⿄⿅⿆⿇⿈⿉⿊⿋⿌⿍⿎⿏⽐⿑⿒⿓⿔⿕⺠⻬⻩⻢⻜⻅⺟⻓",
    "一丨丶丿乙亅二亠人儿入八冂冖冫几凵刀力勹匕匚匸十卜卩厂厶又口囗土士夂夊夕大女子宀寸小尢尸屮山巛工己巾干幺广廴廾弋弓彐彡彳心戈戶手支攴文斗斤方无日曰月木欠止歹殳毋比毛氏气水火爪父爻爿片牙牛犬玄玉瓜瓦甘生用田疋疒癶白皮皿目矛矢石示禸禾穴立竹米糸缶网羊羽老而耒耳聿肉臣自至臼舌舛舟艮色艸虍虫血行衣襾見角言谷豆豕豸貝赤走足身車辛辰辵邑酉采里金長門阜隶隹雨青非面革韋韭音頁風飛食首香馬骨高高髟鬥鬯鬲鬼魚鳥鹵鹿麥麻黃黍黑黹黽鼎鼓鼠鼻齊齒龍龜龠民齐黄马飞见母长",
)
# Some question pages leak this Bopomofo glyph where 广 should be.
KX_RADICALS_TAB[ord("ㄬ")] = ord("广")

_FONT_MAP_PATH = Path(__file__).with_name("resources") / "font_map_table.json"


def _hash_glyph(glyph: Any) -> str:
    if getattr(glyph, "numberOfContours", 0) <= 0:
        return ""
    positions: list[str] = []
    last_index = 0
    for index in range(glyph.numberOfContours):
        end = glyph.endPtsOfContours[index]
        for point_index in range(last_index, end + 1):
            x, y = glyph.coordinates[point_index]
            flag = glyph.flags[point_index] & 0x01
            positions.append(f"{x}{y}{flag}")
        last_index = end + 1
    return hashlib.md5("".join(positions).encode()).hexdigest()


class FontDecoder:
    """Decode Chaoxing's rotated glyph font for question text."""

    def __init__(self, html: str):
        self._glyph_hashes: dict[str, str] = {}
        self._hash_to_char: dict[str, str] = {}
        try:
            self._hash_to_char = {
                glyph_hash: char
                for char, glyph_hash in json.loads(
                    _FONT_MAP_PATH.read_text(encoding="utf-8")
                ).items()
            }
            soup = BeautifulSoup(html, "lxml")
            style = soup.find("style", id="cxSecretStyle")
            if style is None:
                return
            match = re.search(r"base64,([^'\"]+)", style.get_text())
            if match is None:
                return
            font = TTFont(BytesIO(base64.b64decode(match.group(1))), lazy=False)
            glyf = font["glyf"]
            for name in getattr(glyf, "glyphOrder", []):
                if not name.startswith("uni"):
                    continue
                glyph_hash = _hash_glyph(glyf.glyphs[name])
                if glyph_hash:
                    self._glyph_hashes[name] = glyph_hash
        except Exception:
            self._glyph_hashes = {}

    def decode(self, text: str) -> str:
        if not self._glyph_hashes:
            return text
        result: list[str] = []
        for char in text:
            glyph_name = f"uni{ord(char):X}"
            glyph_hash = self._glyph_hashes.get(glyph_name)
            original = self._hash_to_char.get(glyph_hash) if glyph_hash else None
            if original:
                try:
                    result.append(chr(int(original[3:], 16)))
                    continue
                except (ValueError, IndexError):
                    pass
            result.append(char)
        return "".join(result).translate(KX_RADICALS_TAB)
