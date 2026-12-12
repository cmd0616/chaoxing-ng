import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'package:flutter/services.dart';
import 'package:html/parser.dart' as html_parser;

/// Decodes Chaoxing's rotated glyph font for question text.
/// Ported from chaoxing-ng/src/chaoxing_ng/font.py (GPL-3.0).
class FontDecoder {
  Map<String, String> _hashToChar = {};
  final Map<String, String> _glyphHashes = {};

  static const _radicalFrom = '⼀⼁⼂⼃⼄⼅⼆⼇⼈⼉⼊⼋⼌⼍⼎⼏⼐⼑⼒⼓⼔⼕⼖⼗⼘⼙⼚⼛⼜⼝⼞⼟⼠⼡⼢⼣⼤⼥⼦⼧⼨⼩⼪⼫⼬⼭⼮⼯⼰⼱⼲⼳⼴⼵⼶⼷⼸⼹⼺⼻⼼⼽⼾⼿⽀⽁⽂⽃⽄⽅⽆⽇⽈⽉⽊⽋⽌⽍⽎⽏⽐⽑⽒⽓⽔⽕⽖⽗⽘⽙⽚⽛⽜⽝⽞⽟⽠⽡⽢⽣⽤⽥⽦⽧⽨⽩⽪⽫⽬⽭⽮⽯⽰⽱⽲⽳⽴⽵⽶⽷⽸⽹⽺⽻⽼⽽⽾⽿⾀⾁⾂⾃⾄⾅⾆⾇⾈⾉⾊⾋⾌⾍⾎⾏⾐⾑⾒⾓⾔⾕⾖⾗⾘⾙⾚⾛⾜⾝⾞⾟⾠⾡⾢⾣⾤⾥⾦⾧⾨⾩⾪⾫⾬⾭⾮⾯⾰⾱⾲⾳⾴⾵⾶⾷⾸⾹⾺⾻⾼髙⾽⾾⾿⿀⿁⿂⿃⿄⿅⿆⿇⿈⿉⿊⿋⿌⿍⿎⿏⽐⿑⿒⿓⿔⿕⺠⻬⻩⻢⻜⻅⺟⻓';
  static const _radicalTo = '一丨丶丿乙亅二亠人儿入八冂冖冫几凵刀力勹匕匚匸十卜卩厂厶又口囗土士夂夊夕大女子宀寸小尢尸屮山巛工己巾干幺广廴廾弋弓彐彡彳心戈戶手支攴文斗斤方无日曰月木欠止歹殳毋比毛氏气水火爪父爻爿片牙牛犬玄玉瓜瓦甘生用田疋疒癶白皮皿目矛矢石示禸禾穴立竹米糸缶网羊羽老而耒耳聿肉臣自至臼舌舛舟艮色艸虍虫血行衣襾見角言谷豆豕豸貝赤走足身車辛辰辵邑酉采里金長門阜隶隹雨青非面革韋韭音頁風飛食首香馬骨高高髟鬥鬯鬲鬼魚鳥鹵鹿麥麻黃黍黑黹黽鼎鼓鼠鼻齊齒龍龜龠民齐黄马飞见母长';

  static bool _loaded = false;

  static Future<void> loadTable() async {
    if (_loaded) return;
    final text = await rootBundle.loadString('assets/font_map_table.json');
    final decoded = json.decode(text) as Map<String, dynamic>;
    _globalHashToChar = {
      for (final entry in decoded.entries) entry.value.toString(): entry.key.toString(),
    };
    _loaded = true;
  }

  static Map<String, String> _globalHashToChar = {};

  FontDecoder(String html) {
    _hashToChar = Map<String, String>.from(_globalHashToChar);
    try {
      final document = html_parser.parse(html);
      final style = document.querySelector('style#cxSecretStyle');
      if (style == null) return;
      final match = RegExp("base64,([^'\"]+)").firstMatch(style.text);
      if (match == null) return;
      final bytes = base64.decode(match.group(1)!);
      _parseFont(bytes);
    } catch (_) {
      _glyphHashes.clear();
    }
  }

  void _parseFont(Uint8List bytes) {
    final view = ByteData.sublistView(bytes);
    if (view.lengthInBytes < 12) return;
    final numTables = view.getUint16(4);
    int? glyfOffset;
    int? locaOffset;
    int? headOffset;
    int indexToLocFormat = 0;
    for (var i = 0; i < numTables; i++) {
      final pos = 12 + i * 16;
      final tag = String.fromCharCodes(bytes.sublist(pos, pos + 4));
      final offset = view.getUint32(pos + 8);
      if (tag == 'glyf') glyfOffset = offset;
      if (tag == 'loca') locaOffset = offset;
      if (tag == 'head') headOffset = offset;
    }
    if (glyfOffset == null || locaOffset == null || headOffset == null) return;
    indexToLocFormat = view.getUint16(headOffset + 50);
    final glyphCount = view.getUint16(headOffset + 44);
    final cmapCodeToName = _parseCmap(bytes, view);

    for (final entry in cmapCodeToName.entries) {
      final glyphName = entry.value;
      if (!glyphName.startsWith('uni')) continue;
      final index = int.tryParse(glyphName.substring(3), radix: 16);
      if (index == null || index >= glyphCount) continue;
      final start = indexToLocFormat == 0
          ? view.getUint16(locaOffset + index * 2) * 2
          : view.getUint32(locaOffset + index * 4);
      final end = indexToLocFormat == 0
          ? view.getUint16(locaOffset + (index + 1) * 2) * 2
          : view.getUint32(locaOffset + (index + 1) * 4);
      if (end <= start) continue;
      final hash = _hashGlyph(view, glyfOffset + start, glyfOffset + end);
      if (hash.isNotEmpty) _glyphHashes[glyphName] = hash;
    }
  }

  Map<int, String> _parseCmap(Uint8List bytes, ByteData view) {
    final result = <int, String>{};
    final numTables = view.getUint16(4);
    int? cmapOffset;
    for (var i = 0; i < numTables; i++) {
      final pos = 12 + i * 16;
      final tag = String.fromCharCodes(bytes.sublist(pos, pos + 4));
      if (tag == 'cmap') cmapOffset = view.getUint32(pos + 8);
    }
    if (cmapOffset == null) return result;
    final nTables = view.getUint16(cmapOffset + 2);
    for (var i = 0; i < nTables; i++) {
      final platform = view.getUint16(cmapOffset + 4 + i * 8);
      final subOffset = cmapOffset + view.getUint32(cmapOffset + 8 + i * 8);
      if (platform != 3) continue;
      final format = view.getUint16(subOffset);
      if (format == 4) {
        _parseCmap4(view, subOffset, result);
      } else if (format == 12) {
        final nGroups = view.getUint32(subOffset + 12);
        for (var g = 0; g < nGroups; g++) {
          final base = subOffset + 16 + g * 12;
          final start = view.getUint32(base);
          final end = view.getUint32(base + 4);
          final glyph = view.getUint32(base + 8);
          for (var c = start; c <= end && c - start < 65535; c++) {
            result[c] = 'uni${(glyph + c - start).toRadixString(16).toUpperCase()}';
          }
        }
      }
    }
    return result;
  }

  void _parseCmap4(ByteData view, int offset, Map<int, String> result) {
    final segCount = view.getUint16(offset + 6) ~/ 2;
    final endBase = offset + 14;
    final startBase = endBase + segCount * 2 + 2;
    final deltaBase = startBase + segCount * 2;
    final rangeBase = deltaBase + segCount * 2;
    for (var i = 0; i < segCount; i++) {
      final end = view.getUint16(endBase + i * 2);
      final start = view.getUint16(startBase + i * 2);
      if (start > end) continue;
      final delta = view.getUint16(deltaBase + i * 2);
      final rangeOffsetPos = rangeBase + i * 2;
      final rangeOffset = view.getUint16(rangeOffsetPos);
      for (var c = start; c <= end; c++) {
        int glyphIndex;
        if (rangeOffset == 0) {
          glyphIndex = (c + delta) & 0xFFFF;
        } else {
          final glyphPos = rangeOffsetPos + rangeOffset + (c - start) * 2;
          glyphIndex = view.getUint16(glyphPos);
          if (glyphIndex != 0) glyphIndex = (glyphIndex + delta) & 0xFFFF;
        }
        if (glyphIndex != 0) {
          result[c] = 'uni${glyphIndex.toRadixString(16).toUpperCase()}';
        }
      }
    }
  }

  String _hashGlyph(ByteData view, int start, int end) {
    final contours = view.getInt16(start);
    if (contours <= 0) return '';
    var pos = start + 10;
    final endPts = <int>[];
    for (var i = 0; i < contours; i++) {
      endPts.add(view.getUint16(pos));
      pos += 2;
    }
    final instructionLength = view.getUint16(pos);
    pos += 2 + instructionLength;
    final pointCount = endPts.isEmpty ? 0 : endPts.last + 1;
    final flags = <int>[];
    while (flags.length < pointCount) {
      final flag = view.getUint8(pos++);
      flags.add(flag);
      if ((flag & 0x08) != 0) {
        final repeat = view.getUint8(pos++);
        for (var r = 0; r < repeat; r++) {
          flags.add(flag);
        }
      }
    }
    var x = 0;
    final xs = <int>[];
    for (var i = 0; i < pointCount; i++) {
      final flag = flags[i];
      if ((flag & 0x02) != 0) {
        final delta = view.getUint8(pos++);
        x += (flag & 0x10) != 0 ? delta : -delta;
      } else if ((flag & 0x10) == 0) {
        x += view.getInt16(pos);
        pos += 2;
      }
      xs.add(x);
    }
    var y = 0;
    final ys = <int>[];
    for (var i = 0; i < pointCount; i++) {
      final flag = flags[i];
      if ((flag & 0x04) != 0) {
        final delta = view.getUint8(pos++);
        y += (flag & 0x20) != 0 ? delta : -delta;
      } else if ((flag & 0x20) == 0) {
        y += view.getInt16(pos);
        pos += 2;
      }
      ys.add(y);
    }
    final buffer = StringBuffer();
    var last = 0;
    for (final endPoint in endPts) {
      for (var i = last; i <= endPoint && i < pointCount; i++) {
        buffer.write('${xs[i]}${ys[i]}${flags[i] & 0x01}');
      }
      last = endPoint + 1;
    }
    return md5.convert(utf8.encode(buffer.toString())).toString();
  }

  String decode(String text) {
    if (_glyphHashes.isEmpty) return _translateRadicals(text);
    final buffer = StringBuffer();
    for (final rune in text.runes) {
      final char = String.fromCharCode(rune);
      final glyphName = 'uni${rune.toRadixString(16).toUpperCase()}';
      final hash = _glyphHashes[glyphName];
      final original = hash != null ? _hashToChar[hash] : null;
      if (original != null && original.length > 3) {
        final code = int.tryParse(original.substring(3), radix: 16);
        if (code != null) {
          buffer.writeCharCode(code);
          continue;
        }
      }
      buffer.write(char);
    }
    return _translateRadicals(buffer.toString());
  }

  String _translateRadicals(String text) {
    final from = _radicalFrom.runes.toList();
    final to = _radicalTo.runes.toList();
    final buffer = StringBuffer();
    for (final rune in text.runes) {
      final index = from.indexOf(rune);
      buffer.writeCharCode(index >= 0 && index < to.length ? to[index] : rune);
    }
    return buffer.toString();
  }
}
