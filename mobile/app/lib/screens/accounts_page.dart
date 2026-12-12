import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/models.dart';
import '../../providers/app_state.dart';

class AccountsPage extends StatefulWidget {
  const AccountsPage({super.key});

  @override
  State<AccountsPage> createState() => _AccountsPageState();
}

class _AccountsPageState extends State<AccountsPage> {
  final Set<String> _selected = {};

  Future<void> _addAccount() async {
    final state = context.read<AppState>();
    final nameController = TextEditingController(
      text: '账号 ${state.accounts.length + 1}',
    );
    final result = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('添加账号'),
        content: TextField(
          controller: nameController,
          autofocus: true,
          decoration: const InputDecoration(
            labelText: '备注名',
            border: OutlineInputBorder(),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, nameController.text.trim()),
            child: const Text('添加'),
          ),
        ],
      ),
    );
    if (result == null || result.isEmpty || !mounted) return;
    final id = DateTime.now().millisecondsSinceEpoch.toString();
    final profile = AccountProfile(
      id: id,
      name: result,
      config: AppConfig.fromJson(state.config.toJson()),
    );
    await state.saveAccounts([...state.accounts, profile]);
    if (mounted) setState(() => _selected.add(id));
  }

  Future<void> _removeAccount(AccountProfile profile) async {
    final state = context.read<AppState>();
    await state.saveAccounts(
      state.accounts.where((item) => item.id != profile.id).toList(),
    );
    if (mounted) setState(() => _selected.remove(profile.id));
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final selectedProfiles = state.accounts
        .where((item) => _selected.contains(item.id))
        .toList();
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  '已保存 ${state.accounts.length} 个账号，选中 ${selectedProfiles.length} 个',
                  style: const TextStyle(fontSize: 13),
                ),
              ),
              IconButton(
                onPressed: state.running ? null : _addAccount,
                icon: const Icon(Icons.add),
                tooltip: '添加账号',
              ),
            ],
          ),
        ),
        Expanded(
          child: state.accounts.isEmpty
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.people_outline, size: 56, color: Colors.grey),
                      const SizedBox(height: 12),
                      const Text('还没有保存其他账号'),
                      const SizedBox(height: 12),
                      FilledButton(onPressed: _addAccount, child: const Text('添加账号')),
                    ],
                  ),
                )
              : ListView.builder(
                  itemCount: state.accounts.length,
                  itemBuilder: (context, index) {
                    final profile = state.accounts[index];
                    return Card(
                      margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                      child: CheckboxListTile(
                        value: _selected.contains(profile.id),
                        onChanged: state.running ? null : (value) => setState(() {
                          if (value == true) {
                            _selected.add(profile.id);
                          } else {
                            _selected.remove(profile.id);
                          }
                        }),
                        secondary: IconButton(
                          onPressed: () => _removeAccount(profile),
                          icon: const Icon(Icons.delete_outline, color: Colors.red),
                          tooltip: '移除',
                        ),
                        title: Text(profile.name),
                        subtitle: Text(
                          profile.config.cookie.isNotEmpty
                              ? 'Cookie 登录'
                              : profile.config.username.isNotEmpty
                                  ? '账号 ${profile.config.username}'
                                  : '未配置',
                          style: const TextStyle(fontSize: 12),
                        ),
                      ),
                    );
                  },
                ),
        ),
        Padding(
          padding: const EdgeInsets.all(12),
          child: FilledButton.icon(
            onPressed: state.running || selectedProfiles.isEmpty
                ? null
                : () => state.runAccounts(selectedProfiles),
            icon: const Icon(Icons.play_arrow),
            label: Text(
              state.running ? '运行中...' : '运行选中账号 (${selectedProfiles.length})',
            ),
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          ),
        ),
      ],
    );
  }
}
