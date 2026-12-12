import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/models.dart';
import '../../providers/app_state.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _formKey = GlobalKey<FormState>();
  late TextEditingController _cookie;
  late TextEditingController _username;
  late TextEditingController _password;
  late TextEditingController _endpoint;
  late TextEditingController _model;
  late TextEditingController _apiKey;
  late TextEditingController _targetCount;
  late TextEditingController _notificationUrl;
  late TextEditingController _tgChatId;
  bool _useCookie = true;
  double _speed = 1.0;
  bool _submit = true;
  bool _saved = false;
  bool _showAdvanced = false;
  bool _addLearningCount = false;
  String _notificationProvider = '';
  bool _captchaEnabled = true;

  @override
  void initState() {
    super.initState();
    final config = context.read<AppState>().config;
    _cookie = TextEditingController(text: config.cookie);
    _username = TextEditingController(text: config.username);
    _password = TextEditingController(text: config.password);
    _endpoint = TextEditingController(text: config.aiEndpoint);
    _model = TextEditingController(text: config.aiModel);
    _apiKey = TextEditingController(text: config.aiKey);
    _targetCount = TextEditingController(text: config.targetCount.toString());
    _notificationUrl = TextEditingController(text: config.notificationUrl);
    _tgChatId = TextEditingController(text: config.tgChatId);
    _useCookie = config.username.isEmpty || config.cookie.isNotEmpty;
    _speed = config.speed;
    _submit = config.submit;
    _addLearningCount = config.addLearningCount;
    _notificationProvider = config.notificationProvider;
    _captchaEnabled = config.captchaEnabled;
  }

  @override
  void dispose() {
    _cookie.dispose();
    _username.dispose();
    _password.dispose();
    _endpoint.dispose();
    _model.dispose();
    _apiKey.dispose();
    _targetCount.dispose();
    _notificationUrl.dispose();
    _tgChatId.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    final state = context.read<AppState>();
    final config = AppConfig(
      cookie: _useCookie ? _cookie.text.trim() : '',
      username: _useCookie ? '' : _username.text.trim(),
      password: _useCookie ? '' : _password.text,
      aiEndpoint: _endpoint.text.trim().isEmpty
          ? 'https://api.deepseek.com/v1'
          : _endpoint.text.trim(),
      aiModel: _model.text.trim().isEmpty ? 'deepseek-chat' : _model.text.trim(),
      aiKey: _apiKey.text.trim(),
      speed: _speed,
      submit: _submit,
      addLearningCount: _addLearningCount,
      targetCount: int.tryParse(_targetCount.text.trim()) ?? 3,
      notificationProvider: _notificationProvider,
      notificationUrl: _notificationUrl.text.trim(),
      tgChatId: _tgChatId.text.trim(),
      captchaEnabled: _captchaEnabled,
    );
    await state.saveConfig(config);
    if (!mounted) return;
    setState(() => _saved = true);
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('配置已保存')),
    );
  }

  Future<void> _testLogin() async {
    await _save();
    if (!mounted) return;
    final state = context.read<AppState>();
    await state.login();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(state.error ?? (state.loggedIn ? '登录成功' : '登录失败'))),
    );
  }

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Form(
        key: _formKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('登录方式', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 8),
                    RadioGroup<bool>(
                      groupValue: _useCookie,
                      onChanged: (value) {
                        if (value != null) setState(() => _useCookie = value);
                      },
                      child: const Column(
                        children: [
                          RadioListTile<bool>(value: true, title: Text('Cookie（推荐）')),
                          RadioListTile<bool>(value: false, title: Text('手机号 + 密码')),
                        ],
                      ),
                    ),
                    if (_useCookie)
                      TextFormField(
                        controller: _cookie,
                        maxLines: 3,
                        decoration: const InputDecoration(
                          labelText: 'Cookie',
                          hintText: '_uid=...; fid=...; UID=...',
                          border: OutlineInputBorder(),
                        ),
                        validator: (value) => _useCookie && (value ?? '').trim().isEmpty
                            ? '请输入 Cookie 或改用账号密码'
                            : null,
                      )
                    else ...[
                      TextFormField(
                        controller: _username,
                        decoration: const InputDecoration(
                          labelText: '手机号',
                          border: OutlineInputBorder(),
                        ),
                        validator: (value) => !_useCookie && (value ?? '').trim().isEmpty ? '请输入手机号' : null,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _password,
                        obscureText: true,
                        decoration: const InputDecoration(
                          labelText: '密码',
                          border: OutlineInputBorder(),
                        ),
                        validator: (value) => !_useCookie && (value ?? '').isEmpty ? '请输入密码' : null,
                      ),
                    ],
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('AI 答题配置', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 8),
                    TextFormField(
                      controller: _apiKey,
                      obscureText: true,
                      decoration: const InputDecoration(
                        labelText: 'API Key（留空则不答题）',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _endpoint,
                      decoration: const InputDecoration(
                        labelText: 'API Endpoint',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _model,
                      decoration: const InputDecoration(
                        labelText: '模型名称',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text('倍速: ${_speed.toStringAsFixed(1)}x'),
                    Slider(
                      value: _speed,
                      min: 1.0,
                      max: 2.0,
                      divisions: 10,
                      label: '${_speed.toStringAsFixed(1)}x',
                      onChanged: (value) => setState(() => _speed = value),
                    ),
                    SwitchListTile(
                      title: const Text('提交作业（关闭则只保存不提交）'),
                      value: _submit,
                      onChanged: (value) => setState(() => _submit = value),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    InkWell(
                      onTap: () => setState(() => _showAdvanced = !_showAdvanced),
                      child: Row(
                        children: [
                          const Text('高级设置', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                          const Spacer(),
                          Icon(_showAdvanced ? Icons.expand_less : Icons.expand_more),
                        ],
                      ),
                    ),
                    if (_showAdvanced) ...[
                      const SizedBox(height: 12),
                      SwitchListTile(
                        title: const Text('增加学习次数'),
                        subtitle: const Text('每轮访问章节并上报，耗时较长'),
                        value: _addLearningCount,
                        onChanged: (value) => setState(() => _addLearningCount = value),
                      ),
                      TextFormField(
                        controller: _targetCount,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: '目标学习次数',
                          border: OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 12),
                      SwitchListTile(
                        title: const Text('启用验证码人工输入'),
                        subtitle: const Text('视频上报触发验证码时弹窗输入'),
                        value: _captchaEnabled,
                        onChanged: (value) => setState(() => _captchaEnabled = value),
                      ),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        initialValue: _notificationProvider,
                        decoration: const InputDecoration(
                          labelText: '通知方式',
                          border: OutlineInputBorder(),
                        ),
                        items: const [
                          DropdownMenuItem(value: '', child: Text('不推送')),
                          DropdownMenuItem(value: 'ServerChan', child: Text('Server酱')),
                          DropdownMenuItem(value: 'Qmsg', child: Text('Qmsg')),
                          DropdownMenuItem(value: 'Bark', child: Text('Bark')),
                          DropdownMenuItem(value: 'Telegram', child: Text('Telegram')),
                        ],
                        onChanged: (value) => setState(() => _notificationProvider = value ?? ''),
                      ),
                      if (_notificationProvider.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _notificationUrl,
                          decoration: const InputDecoration(
                            labelText: '通知 URL / Token',
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ],
                      if (_notificationProvider == 'Telegram') ...[
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _tgChatId,
                          decoration: const InputDecoration(
                            labelText: 'Telegram Chat ID',
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ],
                    ],
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: _save,
              icon: const Icon(Icons.save),
              label: const Text('保存配置'),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _testLogin,
              icon: const Icon(Icons.login),
              label: const Text('保存并测试登录'),
            ),
            if (_saved) const Padding(
              padding: EdgeInsets.only(top: 8),
              child: Text('配置已保存到本机', textAlign: TextAlign.center, style: TextStyle(color: Colors.green)),
            ),
          ],
        ),
      ),
    );
  }
}
