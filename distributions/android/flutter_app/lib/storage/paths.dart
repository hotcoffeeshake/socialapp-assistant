import 'package:path_provider/path_provider.dart';

class SharedPaths {
  SharedPaths({required this.root});

  final String root;

  static Future<SharedPaths> resolve() async {
    final docs = await getApplicationDocumentsDirectory();
    return SharedPaths(root: '${docs.path}/social_shared');
  }

  String get profilesDir => '$root/profiles';
  String profileDir(String id) => '$profilesDir/$id';
  String messagesFile(String id) => '${profileDir(id)}/messages.jsonl';
  String metaFile(String id) => '${profileDir(id)}/meta.json';
  String dossierFile(String id) => '${profileDir(id)}/dossier.md';
  String feedbackFile(String id) => '${profileDir(id)}/feedback.jsonl';
  String get currentProfileFile => '$root/current_profile_id';
  String get recentProfilesFile => '$root/recent_profile_ids';
  String get settingsFile => '$root/settings.json';
  String get selfProfileFile => '$root/self_profile.json';
  String get latestContextDir => '$root/latest_context';
  String get candidatesFile => '$latestContextDir/candidates.json';
}
