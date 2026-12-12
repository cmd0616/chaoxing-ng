import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;

import '../models/models.dart';
import 'answer.dart';

const Map<String, String> _systemPrompts = {
  'single': '单选题。只选一个选项，输出选项完整内容而不是字母。只输出 JSON：{"Answer": ["答案"]}。',
  'multiple': '多选题。至少选两个选项，输出选项完整内容而不是字母。只输出 JSON：{"Answer": ["答案1", "答案2"]}。',
  'completion': '填空题。只输出 JSON：{"Answer": ["答案"]}。',
  'judgement': '判断题。只能回答“正确”或“错误”。只输出 JSON：{"Answer": ["正确"]}。',
  'shortanswer': '简答题。给出简明完整答案。只输出 JSON：{"Answer": ["答案"]}。',
};

class AiProvider {
  final String endpoint;
  final String model;
  final String apiKey;
  final int maxRetries;
  final http.Client _client;

  AiProvider({
    required this.endpoint,
    required this.model,
    required this.apiKey,
    this.maxRetries = 3,
    http.Client? client,
  }) : _client = client ?? http.Client();

  bool get enabled => apiKey.trim().isNotEmpty;

  void close() => _client.close();

  static String parseAnswerContent(String content) {
    var cleaned = content.trim();
    final fenced = RegExp(r'```(?:json)?\s*(.*?)\s*```', dotAll: true, caseSensitive: false).firstMatch(cleaned);
    if (fenced != null) cleaned = fenced.group(1)!.trim();
    try {
      final payload = json.decode(cleaned);
      if (payload is! Map) return '';
      final answers = payload['Answer'];
      if (answers is List) {
        return answers.map((a) => a.toString().trim()).where((a) => a.isNotEmpty).join('\n');
      }
      if (answers is String) return answers.trim();
      return '';
    } on FormatException {
      return '';
    }
  }

  Future<String> query(Question question) async {
    if (!enabled) return '';
    final system = _systemPrompts[question.type] ?? _systemPrompts['shortanswer']!;
    final options = question.optionLines.join('\n');
    final user = options.isNotEmpty ? '题目：${question.title}\n选项：\n$options' : '题目：${question.title}';

    Object? lastError;
    for (var attempt = 0; attempt < maxRetries; attempt++) {
      try {
        final body = <String, dynamic>{
          'model': model,
          'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': user},
          ],
        };
        if (endpoint.toLowerCase().contains('api.deepseek.com') &&
            model.toLowerCase().startsWith('deepseek-v4')) {
          body['extra_body'] = {'thinking': {'type': 'disabled'}};
        }
        final response = await _client.post(
          Uri.parse('$endpoint/chat/completions'),
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer $apiKey',
          },
          body: json.encode(body),
        );
        if (response.statusCode != 200) {
          throw Exception('AI 返回 HTTP ${response.statusCode}: ${response.body.substring(0, min(200, response.body.length))}');
        }
        final payload = json.decode(response.body) as Map<String, dynamic>;
        final content = (payload['choices'] as List).first['message']['content'] as String? ?? '';
        final answer = parseAnswerContent(content);
        if (answer.isNotEmpty) return answer;
        lastError = 'AI 返回内容无法解析';
      } catch (e) {
        lastError = e;
      }
      if (attempt + 1 < maxRetries) {
        await Future<void>.delayed(Duration(seconds: min(pow(2, attempt).toInt(), 4)));
      }
    }
    throw Exception('AI 答题失败: $lastError');
  }

  Future<List<String>> queryAll(List<Question> questions) async {
    final results = <String>[];
    for (final question in questions) {
      try {
        final answer = await query(question);
        results.add(checkAnswer(answer, question.type) ? answer : '');
      } catch (_) {
        results.add('');
      }
    }
    return results;
  }
}
