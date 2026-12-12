import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/models.dart';

/// Push notifications supported by the desktop build, ported to Dart.
/// Mirrors chaoxing-ng/src/chaoxing_ng/notification.py.
class NotificationService {
  NotificationService(this.config, {http.Client? client})
      : _client = client ?? http.Client();

  final AppConfig config;
  final http.Client _client;

  bool get enabled {
    final provider = config.notificationProvider.trim();
    if (provider.isEmpty || provider == 'DefaultNotification') return false;
    if (config.notificationUrl.trim().isEmpty) return false;
    if (provider == 'Telegram') return config.tgChatId.trim().isNotEmpty;
    return true;
  }

  void close() => _client.close();

  /// Returns true when the notification was delivered.
  Future<bool> send(String message) async {
    if (!enabled) return false;
    try {
      switch (config.notificationProvider.trim()) {
        case 'ServerChan':
          return await _sendServerChan(message);
        case 'Qmsg':
          return await _sendQmsg(message);
        case 'Bark':
          return await _sendBark(message);
        case 'Telegram':
          return await _sendTelegram(message);
        default:
          return false;
      }
    } catch (e) {
      return false;
    }
  }

  Future<bool> _sendServerChan(String message) async {
    final response = await _client.post(
      Uri.parse(config.notificationUrl.trim()),
      headers: {'Content-Type': 'application/json;charset=utf-8'},
      body: json.encode({'text': message, 'desp': message}),
    ).timeout(const Duration(seconds: 15));
    return response.statusCode == 200;
  }

  Future<bool> _sendQmsg(String message) async {
    final response = await _client
        .get(Uri.parse(config.notificationUrl.trim()).replace(
              queryParameters: {'msg': message},
            ))
        .timeout(const Duration(seconds: 15));
    return response.statusCode == 200;
  }

  Future<bool> _sendBark(String message) async {
    final response = await _client
        .get(Uri.parse(config.notificationUrl.trim()).replace(
              queryParameters: {'body': message},
            ))
        .timeout(const Duration(seconds: 15));
    return response.statusCode == 200;
  }

  Future<bool> _sendTelegram(String message) async {
    final response = await _client
        .post(
          Uri.parse(config.notificationUrl.trim()),
          body: {
            'chat_id': config.tgChatId.trim(),
            'text': message,
            'parse_mode': 'HTML',
          },
        )
        .timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) return false;
    try {
      final payload = json.decode(response.body) as Map<String, dynamic>;
      return payload['ok'] == true;
    } on FormatException {
      return false;
    }
  }
}
