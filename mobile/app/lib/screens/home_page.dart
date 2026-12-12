import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/models.dart';
import '../../providers/app_state.dart';

class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  List<Course> _courses = [];
  final Set<String> _selectedCourses = {};
  final Map<String, List<Chapter>> _chapters = {};
  final Map<String, Set<String>> _selectedChapters = {};
  final Map<String, int> _remainingTasks = {};
  final Set<String> _expandedCourses = {};
  bool _loading = false;
  final Set<String> _loadingChapters = {};
  int _section = 0; // 0 = 课程, 1 = 日志, 2 = 结果

  Future<void> _loadCourses() async {
    final state = context.read<AppState>();
    setState(() => _loading = true);
    try {
      _courses = await state.listCourses();
      state.addLog('INFO', '已加载 ${_courses.length} 门课程');
      if (mounted) setState(() {});
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(state.error ?? '加载课程失败')),
        );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _toggleCourse(Course course) async {
    final expanded = _expandedCourses.contains(course.courseId);
    setState(() {
      if (expanded) {
        _expandedCourses.remove(course.courseId);
      } else {
        _expandedCourses.add(course.courseId);
      }
    });
    if (expanded || _chapters.containsKey(course.courseId)) return;

    final state = context.read<AppState>();
    setState(() => _loadingChapters.add(course.courseId));
    try {
      final chapters = await state.listChapters(course);
      final counts = await state.loadChapterTaskCounts(course);
      if (!mounted) return;
      setState(() {
        _chapters[course.courseId] = chapters;
        _remainingTasks.addAll(counts);
        _selectedChapters[course.courseId] = <String>{};
        for (final chapter in chapters) {
          if ((counts[chapter.id] ?? 0) > 0) {
            _selectedChapters[course.courseId]!.add(chapter.id);
          }
        }
      });
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(state.error ?? '加载章节失败')),
        );
      }
    } finally {
      if (mounted) setState(() => _loadingChapters.remove(course.courseId));
    }
  }

  void _toggleChapter(Course course, Chapter chapter) {
    setState(() {
      final selected = _selectedChapters.putIfAbsent(course.courseId, () => <String>{});
      if (selected.contains(chapter.id)) {
        selected.remove(chapter.id);
      } else {
        selected.add(chapter.id);
      }
    });
  }

  void _selectAllChapters(Course course, bool select) {
    setState(() {
      final chapters = _chapters[course.courseId] ?? const <Chapter>[];
      _selectedChapters[course.courseId] =
          select ? chapters.map((c) => c.id).toSet() : <String>{};
    });
  }

  Future<void> _run() async {
    final state = context.read<AppState>();
    if (_selectedCourses.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('请先勾选要运行的课程')),
      );
      return;
    }
    final courses = _courses.where((c) => _selectedCourses.contains(c.courseId)).toList();
    final chapterIds = <String>{};
    var useChapterFilter = false;
    for (final course in courses) {
      final selected = _selectedChapters[course.courseId];
      if (selected != null && selected.isNotEmpty) {
        useChapterFilter = true;
        chapterIds.addAll(selected);
      }
    }
    setState(() => _section = 1);
    await state.runCourses(
      courses,
      chapterIds: useChapterFilter ? chapterIds.toList() : null,
    );
    if (mounted) setState(() => _section = 2);
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    return Column(
      children: [
        if (state.running)
          LinearProgressIndicator(
            value: state.progressTotal > 0 ? state.progressDone / state.progressTotal : null,
          ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  '${state.status} · 完成 ${state.outcomes.where((o) => o.status == "success").length}/${state.outcomes.length}',
                  style: const TextStyle(fontSize: 13),
                ),
              ),
              IconButton(
                onPressed: _loading ? null : _loadCourses,
                icon: const Icon(Icons.refresh),
                tooltip: '加载课程',
              ),
              if (state.running)
                IconButton(
                  onPressed: state.cancel,
                  icon: const Icon(Icons.stop_circle, color: Colors.red),
                  tooltip: '停止',
                ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Row(
            children: [
              Expanded(child: _tabButton(0, '课程 (${_courses.length})')),
              const SizedBox(width: 8),
              Expanded(child: _tabButton(1, '日志 (${state.logs.length})')),
              const SizedBox(width: 8),
              Expanded(child: _tabButton(2, '结果 (${state.outcomes.length})')),
            ],
          ),
        ),
        const SizedBox(height: 8),
        Expanded(
          child: switch (_section) {
            0 => _buildCourses(),
            1 => _buildLogs(state),
            _ => _buildResults(state),
          },
        ),
        Padding(
          padding: const EdgeInsets.all(12),
          child: FilledButton.icon(
            onPressed: state.running || _courses.isEmpty ? null : _run,
            icon: const Icon(Icons.play_arrow),
            label: Text(state.running ? '运行中...' : '运行选中课程 (${_selectedCourses.length})'),
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
          ),
        ),
      ],
    );
  }

  Widget _tabButton(int index, String label) {
    return OutlinedButton(
      onPressed: () => setState(() => _section = index),
      style: OutlinedButton.styleFrom(
        backgroundColor: _section == index ? Colors.blue.shade50 : null,
        padding: const EdgeInsets.symmetric(horizontal: 4),
      ),
      child: Text(label, style: const TextStyle(fontSize: 12)),
    );
  }

  Widget _buildCourses() {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_courses.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.school_outlined, size: 56, color: Colors.grey),
            const SizedBox(height: 12),
            const Text('还没有加载课程'),
            const SizedBox(height: 12),
            FilledButton(onPressed: _loadCourses, child: const Text('点击加载课程')),
          ],
        ),
      );
    }
    return ListView.builder(
      itemCount: _courses.length,
      itemBuilder: (context, index) {
        final course = _courses[index];
        final selected = _selectedCourses.contains(course.courseId);
        final expanded = _expandedCourses.contains(course.courseId);
        final chapters = _chapters[course.courseId] ?? const <Chapter>[];
        final loadingChapters = _loadingChapters.contains(course.courseId);
        return Card(
          margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
          child: Column(
            children: [
              CheckboxListTile(
                value: selected,
                onChanged: (value) => setState(() {
                  if (value == true) {
                    _selectedCourses.add(course.courseId);
                  } else {
                    _selectedCourses.remove(course.courseId);
                  }
                }),
                title: Text(course.title, style: const TextStyle(fontSize: 14)),
                subtitle: Text('${course.teacher} · ${course.courseId}'),
                secondary: IconButton(
                  onPressed: () => _toggleCourse(course),
                  icon: loadingChapters
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : Icon(expanded ? Icons.expand_less : Icons.expand_more),
                  tooltip: expanded ? '收起章节' : '展开章节',
                ),
              ),
              if (expanded)
                _buildChapterList(course, chapters),
            ],
          ),
        );
      },
    );
  }

  Widget _buildChapterList(Course course, List<Chapter> chapters) {
    if (chapters.isEmpty) {
      return const Padding(
        padding: EdgeInsets.fromLTRB(16, 0, 16, 12),
        child: Text('没有章节数据', style: TextStyle(fontSize: 12, color: Colors.grey)),
      );
    }
    final selected = _selectedChapters[course.courseId] ?? <String>{};
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 8, 0),
          child: Row(
            children: [
              Expanded(
                child: Text(
                  '章节 ${selected.length}/${chapters.length}',
                  style: const TextStyle(fontSize: 12, color: Colors.black54),
                ),
              ),
              TextButton(
                onPressed: () => _selectAllChapters(course, true),
                child: const Text('全选', style: TextStyle(fontSize: 12)),
              ),
              TextButton(
                onPressed: () => _selectAllChapters(course, false),
                child: const Text('全不选', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ),
        ...chapters.map((chapter) {
          final remaining = _remainingTasks[chapter.id] ?? 0;
          return CheckboxListTile(
            dense: true,
            value: selected.contains(chapter.id),
            onChanged: (value) => _toggleChapter(course, chapter),
            title: Text(chapter.title, style: const TextStyle(fontSize: 13)),
            subtitle: Text(
              remaining > 0 ? '剩余任务 $remaining' : '无未完成任务',
              style: TextStyle(
                fontSize: 11,
                color: remaining > 0 ? Colors.orange.shade800 : Colors.grey,
              ),
            ),
            controlAffinity: ListTileControlAffinity.leading,
          );
        }),
        const SizedBox(height: 6),
      ],
    );
  }

  Widget _buildLogs(AppState state) {
    if (state.logs.isEmpty) {
      return const Center(child: Text('暂无日志'));
    }
    return ListView.builder(
      itemCount: state.logs.length,
      itemBuilder: (context, index) {
        final log = state.logs[index];
        final color = log.level == 'ERROR'
            ? Colors.red.shade700
            : log.level == 'WARNING'
                ? Colors.orange.shade800
                : Colors.black87;
        final time = '${log.time.hour.toString().padLeft(2, '0')}:'
            '${log.time.minute.toString().padLeft(2, '0')}:'
            '${log.time.second.toString().padLeft(2, '0')}';
        return Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
          child: RichText(
            text: TextSpan(
              style: const TextStyle(fontSize: 12, fontFamily: 'monospace'),
              children: [
                TextSpan(text: '[$time] ', style: const TextStyle(color: Colors.grey)),
                TextSpan(text: '${log.level} ', style: TextStyle(color: color, fontWeight: FontWeight.bold)),
                TextSpan(text: log.message, style: TextStyle(color: color)),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildResults(AppState state) {
    if (state.outcomes.isEmpty) {
      return const Center(child: Text('暂无结果'));
    }
    var success = 0, failed = 0, skipped = 0;
    for (final outcome in state.outcomes) {
      if (outcome.status == 'success') success++;
      if (outcome.status == 'failed') failed++;
      if (outcome.status == 'skipped') skipped++;
    }
    return ListView(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('汇总', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                const SizedBox(height: 8),
                Text('完成 $success · 失败 $failed · 跳过 $skipped',
                    style: const TextStyle(fontSize: 13)),
                const SizedBox(height: 4),
                Text(
                  failed + skipped == 0 ? '结果: 全部完成' : '结果: 存在未完成项',
                  style: TextStyle(
                    fontSize: 13,
                    color: failed + skipped == 0 ? Colors.green : Colors.orange.shade800,
                  ),
                ),
              ],
            ),
          ),
        ),
        ...state.outcomes.map((outcome) => Card(
              margin: const EdgeInsets.symmetric(vertical: 3),
              child: ExpansionTile(
                dense: true,
                title: Text(
                  '${outcome.course} / ${outcome.chapter}',
                  style: const TextStyle(fontSize: 13),
                ),
                subtitle: Text(outcome.detail, style: const TextStyle(fontSize: 11)),
                trailing: _statusChip(outcome.status),
                children: outcome.taskDetails
                    .map((task) => ListTile(
                          dense: true,
                          title: Text(task.detail, style: const TextStyle(fontSize: 12)),
                          trailing: _statusChip(task.status),
                        ))
                    .toList(),
              ),
            )),
      ],
    );
  }

  Widget _statusChip(String status) {
    final (color, label) = switch (status) {
      'success' => (Colors.green, '成功'),
      'failed' => (Colors.red, '失败'),
      _ => (Colors.orange, '跳过'),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Text(label, style: TextStyle(fontSize: 11, color: color)),
    );
  }
}
