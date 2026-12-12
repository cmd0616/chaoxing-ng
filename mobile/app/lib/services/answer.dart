import 'dart:math';

import '../models/models.dart';

const Set<String> _trueValues = {
  'true', 't', '1', '对', '正确', '√', '是', 'yes', 'y',
};
const Set<String> _falseValues = {
  'false', 'f', '0', '错', '错误', '×', 'x', '否', 'no', 'n', '不对', '不正确',
};

const List<String> _separators = [
  '\n', ',', '，', '|', '\r', '\t', '#', '*', '-', '_', '+', '@', '~', '/', '\\', '.', '&', ' ', '、',
];
const List<String> _strongSeparators = ['\n', '|', '#', '\t', '\r'];

List<String> cutAnswer(String answer) {
  final text = answer.trim();
  if (text.isEmpty) return [];
  for (final separator in _separators) {
    final parts = text.split(separator).map((s) => s.trim()).where((s) => s.isNotEmpty).toList();
    if (parts.length > 1) return parts;
  }
  return [text];
}

int checkJudgement(String answer) {
  final text = answer.trim().toLowerCase();
  if (_trueValues.contains(text)) return 1;
  if (_falseValues.contains(text)) return 0;
  return -1;
}

bool checkAnswer(String answer, String questionType) {
  final text = answer.trim();
  if (text.isEmpty) return false;
  switch (questionType) {
    case 'single':
      final multi = _strongSeparators.any((sep) => text.split(sep).where((s) => s.isNotEmpty).length > 1);
      return !multi && checkJudgement(text) == -1;
    case 'multiple':
      return cutAnswer(text).isNotEmpty && checkJudgement(text) == -1;
    case 'completion':
      return text.isNotEmpty;
    case 'judgement':
      return checkJudgement(text) != -1;
    default:
      return true;
  }
}

bool judgementSelect(String answer) => checkJudgement(answer) == 1;

String answerToField(Question question, String answer) {
  final text = answer.trim();
  if (text.isEmpty) return '';

  if (question.type == 'judgement') {
    return judgementSelect(text) ? 'true' : 'false';
  }

  if (question.type == 'single' || question.type == 'multiple') {
    final entries = <MapEntry<String, String>>[];
    for (final option in question.optionLines) {
      final prefix = RegExp(r'^([A-Za-z])\s*[\.、:：\)）]?\s*').firstMatch(option);
      final letter = (prefix?.group(1) ?? option.substring(0, 1)).toUpperCase();
      final cleaned = option.replaceFirst(RegExp(r'^[A-Za-z][\.、:：\)）]?\s*'), '').trim();
      entries.add(MapEntry(cleaned, letter));
    }
    final candidates = cutAnswer(text);
    final matched = <String>[];
    for (final candidate in candidates) {
      final bare = candidate.trim().toUpperCase();
      if (RegExp(r'^[A-Za-z]$').hasMatch(bare) && entries.any((e) => e.value == bare)) {
        matched.add(bare);
        continue;
      }
      final normalized = candidate.replaceFirst(RegExp(r'^[A-Za-z][\.、:：\)）]?\s*'), '').trim();
      final exactMatches = entries.where((e) => e.key.isNotEmpty && e.key == normalized).map((e) => e.value).toList();
      final exact = exactMatches.isNotEmpty ? exactMatches.first : null;
      if (exact != null) {
        matched.add(exact);
        continue;
      }
      final substringMatches = entries
          .where((e) => normalized.isNotEmpty && (normalized.contains(e.key) || e.key.contains(normalized)))
          .map((e) => e.value)
          .toList();
      if (substringMatches.isNotEmpty) matched.add(substringMatches.first);
    }
    if (matched.isEmpty) return '';
    final unique = matched.toSet().toList()..sort();
    return question.type == 'single' ? unique.first : unique.join();
  }
  return text;
}

String randomAnswer(String options, String questionType) {
  final random = Random();
  if (questionType == 'judgement') return random.nextBool() ? 'true' : 'false';
  final lines = options.split('\n').map((s) => s.trim()).where((s) => s.isNotEmpty).toList();
  final letters = <String>[];
  for (final line in lines) {
    final match = RegExp(r'^([A-Za-z])').firstMatch(line);
    if (match != null) letters.add(match.group(1)!.toUpperCase());
  }
  if (letters.isEmpty) return '';
  if (questionType == 'single') return letters[random.nextInt(letters.length)];
  if (questionType == 'multiple') {
    final count = letters.length > 1 ? 2 + random.nextInt(min(4, letters.length) - 1) : 1;
    final sample = List<String>.from(letters)..shuffle(random);
    final selected = sample.take(count).toList()..sort();
    return selected.join();
  }
  return '';
}

String normalizeAnswerText(String value) {
  var text = value.replaceAll(RegExp(r'\s+'), '').toUpperCase();
  const trueNorm = {'TRUE', 'T', '1', '对', '正确', '√', '是', 'YES', 'Y'};
  const falseNorm = {'FALSE', 'F', '0', '错', '错误', '×', 'X', '否', 'NO', 'N', '不对', '不正确'};
  if (trueNorm.contains(text)) return 'TRUE';
  if (falseNorm.contains(text)) return 'FALSE';
  if (RegExp(r'^[A-Z0-9]+$').hasMatch(text)) return text;
  text = text.replaceFirst(RegExp(r'^[A-Z][\.、:：\)）]?'), '');
  return text.replaceAll(RegExp(r'[，。.,、；;:：!！?？\-_/\\]'), '');
}
