import 'dart:typed_data';

import 'client.dart';

/// Verifies the anti-bot challenge shown by Chaoxing when a video report is
/// rejected with 403. The desktop version can use ddddocr; on mobile the user
/// reads the image and types the code.
class CaptchaSolver {
  CaptchaSolver({
    required this.client,
    required this.askUser,
    this.enabled = true,
  });

  final ChaoxingClient client;
  final Future<String?> Function(Uint8List image) askUser;
  final bool enabled;

  Future<bool> tryPass() async {
    if (!enabled) return false;
    for (var attempt = 0; attempt < 3; attempt++) {
      try {
        final image = await client.fetchCaptchaImage();
        final code = await askUser(Uint8List.fromList(image));
        if (code == null || code.trim().isEmpty) continue;
        if (await client.submitCaptcha(code)) return true;
      } on ChaoxingException {
        continue;
      }
    }
    return false;
  }
}
