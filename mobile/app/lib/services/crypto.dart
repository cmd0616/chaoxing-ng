import 'dart:convert';

import 'package:crypto/crypto.dart' as crypto;
import 'package:encrypt/encrypt.dart' as enc;

/// Ported from chaoxing-ng/src/chaoxing_ng/auth.py (GPL-3.0).
/// AES CBC with key == IV, PKCS7 padding, base64 output.
class AesCipher {
  static const _keyBytes = 'u2oh6Vu^HWe4_AES';

  static String encrypt(String plaintext) {
    final key = enc.Key.fromUtf8(_keyBytes);
    final iv = enc.IV.fromUtf8(_keyBytes);
    final encrypter = enc.Encrypter(enc.AES(key, mode: enc.AESMode.cbc));
    return base64.encode(encrypter.encrypt(plaintext, iv: iv).bytes);
  }

  /// MD5 hex used by video progress signatures.
  static String md5(String text) => crypto.md5.convert(utf8.encode(text)).toString();
}
