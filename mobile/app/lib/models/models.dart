class Course {
  final String courseId;
  final String classId;
  final String cpi;
  final String title;
  final String teacher;
  final String description;

  const Course({
    required this.courseId,
    required this.classId,
    required this.cpi,
    required this.title,
    this.teacher = '',
    this.description = '',
  });
}

class Chapter {
  final String id;
  final String title;
  final int jobCount;
  final bool hasFinishedHint;
  final bool needUnlock;

  const Chapter({
    required this.id,
    required this.title,
    this.jobCount = 1,
    this.hasFinishedHint = false,
    this.needUnlock = false,
  });
}

class JobInfo {
  final String ktoken;
  final String mtEnc;
  final String defenc;
  final String cpi;
  final String qnenc;
  final String knowledgeId;
  final String userId;
  final String clazzId;
  final bool notOpen;

  const JobInfo({
    this.ktoken = '',
    this.mtEnc = '',
    this.defenc = '',
    this.cpi = '',
    this.qnenc = '',
    this.knowledgeId = '',
    this.userId = '',
    this.clazzId = '',
    this.notOpen = false,
  });

  JobInfo merge(JobInfo other) => JobInfo(
        ktoken: ktoken.isNotEmpty ? ktoken : other.ktoken,
        mtEnc: mtEnc.isNotEmpty ? mtEnc : other.mtEnc,
        defenc: defenc.isNotEmpty ? defenc : other.defenc,
        cpi: cpi.isNotEmpty ? cpi : other.cpi,
        qnenc: qnenc.isNotEmpty ? qnenc : other.qnenc,
        knowledgeId: knowledgeId.isNotEmpty ? knowledgeId : other.knowledgeId,
        userId: userId.isNotEmpty ? userId : other.userId,
        clazzId: clazzId.isNotEmpty ? clazzId : other.clazzId,
        notOpen: notOpen || other.notOpen,
      );
}

class Task {
  final String type;
  final String jobid;
  final String title;
  final String otherInfo;
  final String mid;
  final String enc;
  final String aid;
  final String jtoken;
  final String objectId;
  final int playTime;
  final String rt;
  final String attDuration;
  final String attDurationEnc;
  final String videoFaceCaptureEnc;
  final String liveId;
  final String streamName;
  final String vdoid;
  final Map<String, dynamic> raw;
  bool passedHint;

  Task({
    required this.type,
    this.jobid = '',
    this.title = '',
    this.otherInfo = '',
    this.mid = '',
    this.enc = '',
    this.aid = '',
    this.jtoken = '',
    this.objectId = '',
    this.playTime = 0,
    this.rt = '',
    this.attDuration = '',
    this.attDurationEnc = '',
    this.videoFaceCaptureEnc = '',
    this.liveId = '',
    this.streamName = '',
    this.vdoid = '',
    Map<String, dynamic>? raw,
    this.passedHint = false,
  }) : raw = raw ?? {};

  String get dedupKey => [type, jobid, mid, title, raw['reason'] ?? ''].join('\u0001');

  String get label {
    switch (type) {
      case 'video':
        return '视频';
      case 'document':
        return '文档';
      case 'read':
        return '阅读';
      case 'workid':
        return '作业';
      case 'live':
        return '直播';
      default:
        return '不支持';
    }
  }
}

class Question {
  final String id;
  final String title;
  final String options;
  final String type;
  final String typeCode;
  String answer;

  Question({
    required this.id,
    required this.title,
    required this.options,
    required this.type,
    this.typeCode = '',
    this.answer = '',
  });

  List<String> get optionLines => options
      .split('\n')
      .map((line) => line.trim())
      .where((line) => line.isNotEmpty)
      .map((line) => line.replaceFirst(RegExp(r'^[A-Za-z][\.、:：\)）]?\s*'), ''))
      .toList();
}

class WorkPaper {
  final Map<String, String> form;
  final List<Question> questions;
  final String answerWqbid;

  const WorkPaper({
    required this.form,
    required this.questions,
    required this.answerWqbid,
  });
}

class WorkResult {
  final bool allCorrect;
  final double score;
  final List<String> feedback;
  final int unknown;

  const WorkResult({
    required this.allCorrect,
    required this.score,
    this.feedback = const [],
    this.unknown = 0,
  });
}

class TaskOutcome {
  final String status; // success | failed | skipped
  final String detail;

  const TaskOutcome(this.status, this.detail);

  bool get isSuccess => status == 'success';
  bool get isSkipped => status == 'skipped';
}

class ChapterOutcome {
  final String course;
  final String chapter;
  final String status;
  final String detail;
  final List<TaskOutcome> taskDetails;
  final bool notOpen;

  const ChapterOutcome(
    this.course,
    this.chapter,
    this.status,
    this.detail, {
    this.taskDetails = const [],
    this.notOpen = false,
  });
}

class AppConfig {
  String cookie;
  String username;
  String password;
  String aiEndpoint;
  String aiModel;
  String aiKey;
  double speed;
  bool submit;
  double coverRate;
  bool addLearningCount;
  int targetCount;
  String notificationProvider;
  String notificationUrl;
  String tgChatId;
  bool captchaEnabled;

  AppConfig({
    this.cookie = '',
    this.username = '',
    this.password = '',
    this.aiEndpoint = 'https://api.deepseek.com/v1',
    this.aiModel = 'deepseek-chat',
    this.aiKey = '',
    this.speed = 1.0,
    this.submit = true,
    this.coverRate = 0.8,
    this.addLearningCount = false,
    this.targetCount = 3,
    this.notificationProvider = '',
    this.notificationUrl = '',
    this.tgChatId = '',
    this.captchaEnabled = true,
  });

  Map<String, dynamic> toJson() => {
        'cookie': cookie,
        'username': username,
        'password': password,
        'aiEndpoint': aiEndpoint,
        'aiModel': aiModel,
        'aiKey': aiKey,
        'speed': speed,
        'submit': submit,
        'coverRate': coverRate,
        'addLearningCount': addLearningCount,
        'targetCount': targetCount,
        'notificationProvider': notificationProvider,
        'notificationUrl': notificationUrl,
        'tgChatId': tgChatId,
        'captchaEnabled': captchaEnabled,
      };

  factory AppConfig.fromJson(Map<String, dynamic> json) => AppConfig(
        cookie: json['cookie'] as String? ?? '',
        username: json['username'] as String? ?? '',
        password: json['password'] as String? ?? '',
        aiEndpoint: json['aiEndpoint'] as String? ?? 'https://api.deepseek.com/v1',
        aiModel: json['aiModel'] as String? ?? 'deepseek-chat',
        aiKey: json['aiKey'] as String? ?? '',
        speed: (json['speed'] as num?)?.toDouble() ?? 1.0,
        submit: json['submit'] as bool? ?? true,
        coverRate: (json['coverRate'] as num?)?.toDouble() ?? 0.8,
        addLearningCount: json['addLearningCount'] as bool? ?? false,
        targetCount: (json['targetCount'] as num?)?.toInt() ?? 3,
        notificationProvider: json['notificationProvider'] as String? ?? '',
        notificationUrl: json['notificationUrl'] as String? ?? '',
        tgChatId: json['tgChatId'] as String? ?? '',
        captchaEnabled: json['captchaEnabled'] as bool? ?? true,
      );
}

/// A saved account profile so several accounts can be managed side by side.
class AccountProfile {
  String id;
  String name;
  AppConfig config;

  AccountProfile({
    required this.id,
    required this.name,
    required this.config,
  });

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'config': config.toJson(),
      };

  factory AccountProfile.fromJson(Map<String, dynamic> json) => AccountProfile(
        id: (json['id'] ?? '').toString(),
        name: (json['name'] ?? '').toString(),
        config: AppConfig.fromJson(
          (json['config'] as Map?)?.cast<String, dynamic>() ?? const {},
        ),
      );
}
