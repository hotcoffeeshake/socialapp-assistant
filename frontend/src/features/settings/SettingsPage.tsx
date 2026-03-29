import { useEffect, useState } from 'react';

import { AppShell } from '../../components/AppShell';
import { Panel } from '../../components/Panel';
import { StatusBadge } from '../../components/StatusBadge';
import {
  deleteKnowledgeItem,
  getKnowledgeItems,
  getLearningReport,
  getLlmSettings,
  getProviderDefaults,
  getVisionSettings,
  runLlmTest,
  saveLlmSettings,
  saveVisionSettings,
  uploadKnowledgeFile,
  type KnowledgeItem,
  type LearningReport,
} from './api';
import { KnowledgePanel } from './KnowledgePanel';
import { LearningPanel } from './LearningPanel';
import { LlmPanel } from './LlmPanel';
import { SettingsNav, type SettingsSection } from './SettingsNav';
import { VisionPanel } from './VisionPanel';

type SettingsPageProps = {
  initialSection?: SettingsSection;
};

export function SettingsPage({ initialSection = 'vision' }: SettingsPageProps) {
  const [section, setSection] = useState<SettingsSection>(initialSection);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [visionStatus, setVisionStatus] = useState('Vision config: loading');
  const [llmStatus, setLlmStatus] = useState('LLM config: loading');
  const [llmTestStatus, setLlmTestStatus] = useState('LLM test: idle');
  const [knowledgeTitle, setKnowledgeTitle] = useState('');
  const [knowledgeFile, setKnowledgeFile] = useState<File | null>(null);
  const [knowledgeItems, setKnowledgeItems] = useState<KnowledgeItem[]>([]);
  const [learningProfileId, setLearningProfileId] = useState('');
  const [learningReport, setLearningReport] = useState<LearningReport | null>(null);
  const [visionForm, setVisionForm] = useState({
    provider: 'zai',
    baseUrl: '',
    model: '',
    timeout: 30,
    insecure: false,
    apiKey: '',
  });
  const [llmForm, setLlmForm] = useState({
    enabled: false,
    provider: 'xenodia',
    baseUrl: '',
    model: '',
    timeout: 30,
    insecure: false,
    prompt: '',
    apiKey: '',
  });

  async function loadAll() {
    setLoading(true);
    try {
      const [vision, llm, knowledge, learning] = await Promise.all([
        getVisionSettings(),
        getLlmSettings(),
        getKnowledgeItems(),
        getLearningReport(''),
      ]);

      setVisionForm({
        provider: vision.vision_provider || 'zai',
        baseUrl: vision.vision_base_url || '',
        model: vision.vision_model || '',
        timeout: Number(vision.vision_timeout || 30),
        insecure: Boolean(vision.vision_insecure_skip_verify),
        apiKey: '',
      });
      setVisionStatus(
        `Vision config: provider=${vision.vision_provider || '(empty)'} model=${vision.vision_model || '(empty)'} key=${
          vision.vision_api_key_present ? 'present' : 'local secret'
        }`,
      );

      setLlmForm({
        enabled: Boolean(llm.llm_enabled),
        provider: llm.llm_provider || 'xenodia',
        baseUrl: llm.llm_base_url || '',
        model: llm.llm_model || '',
        timeout: Number(llm.llm_timeout || 30),
        insecure: Boolean(llm.llm_insecure_skip_verify),
        prompt: llm.llm_system_prompt || '',
        apiKey: '',
      });
      setLlmStatus(
        `LLM config: enabled=${llm.llm_enabled ? 'yes' : 'no'} provider=${llm.llm_provider || '(empty)'} model=${
          llm.llm_model || '(empty)'
        } key=${llm.llm_api_key_present ? 'present' : 'local secret'}`,
      );

      setKnowledgeItems(knowledge.items || []);
      setLearningReport(learning);
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to load settings';
      setVisionStatus(`Vision config: ${message}`);
      setLlmStatus(`LLM config: ${message}`);
      setLlmTestStatus(`LLM test: ${message}`);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  function updateVision(field: string, value: string | number | boolean) {
    setVisionForm((current) => {
      if (field === 'provider') {
        const defaults = getProviderDefaults('vision', String(value));
        return {
          ...current,
          provider: String(value),
          baseUrl: current.baseUrl || defaults.baseUrl,
          model: current.model || defaults.model,
        };
      }
      return { ...current, [field]: value };
    });
  }

  function updateLlm(field: string, value: string | number | boolean) {
    setLlmForm((current) => {
      if (field === 'provider') {
        const defaults = getProviderDefaults('llm', String(value));
        return {
          ...current,
          provider: String(value),
          baseUrl: current.baseUrl || defaults.baseUrl,
          model: current.model || defaults.model,
        };
      }
      return { ...current, [field]: value };
    });
  }

  async function handleVisionSave() {
    setSaving(true);
    try {
      await saveVisionSettings({
        ocr_provider: 'glm_ocr',
        vision_provider: visionForm.provider,
        vision_base_url: visionForm.baseUrl || null,
        vision_model: visionForm.model || null,
        vision_timeout: visionForm.timeout,
        vision_insecure_skip_verify: visionForm.insecure,
        ...(visionForm.apiKey.trim() ? { vision_api_key: visionForm.apiKey.trim() } : {}),
      });
      setVisionStatus(`Vision config: saved for ${visionForm.provider}`);
      setVisionForm((current) => ({ ...current, apiKey: '' }));
      await loadAll();
    } catch (error) {
      setVisionStatus(`Vision config: ${error instanceof Error ? error.message : 'save failed'}`);
    } finally {
      setSaving(false);
    }
  }

  async function handleLlmSave() {
    setSaving(true);
    try {
      await saveLlmSettings({
        llm_enabled: llmForm.enabled,
        llm_provider: llmForm.provider,
        llm_base_url: llmForm.baseUrl || null,
        llm_model: llmForm.model || null,
        llm_timeout: llmForm.timeout,
        llm_insecure_skip_verify: llmForm.insecure,
        llm_system_prompt: llmForm.prompt || null,
        ...(llmForm.apiKey.trim() ? { llm_api_key: llmForm.apiKey.trim() } : {}),
      });
      setLlmStatus(`LLM config: saved for ${llmForm.provider}`);
      setLlmForm((current) => ({ ...current, apiKey: '' }));
      await loadAll();
    } catch (error) {
      setLlmStatus(`LLM config: ${error instanceof Error ? error.message : 'save failed'}`);
    } finally {
      setSaving(false);
    }
  }

  async function handleLlmTest() {
    setSaving(true);
    setLlmTestStatus('LLM test: running');
    try {
      const result = await runLlmTest({
        llm_enabled: llmForm.enabled,
        llm_provider: llmForm.provider,
        llm_base_url: llmForm.baseUrl || null,
        llm_model: llmForm.model || null,
        llm_timeout: llmForm.timeout,
        llm_insecure_skip_verify: llmForm.insecure,
        llm_system_prompt: llmForm.prompt || null,
        ...(llmForm.apiKey.trim() ? { llm_api_key: llmForm.apiKey.trim() } : {}),
      });
      setLlmTestStatus(`LLM test: ${result.latency_seconds}s · ${result.preview_reply || '(empty)'}`);
    } catch (error) {
      setLlmTestStatus(`LLM test: ${error instanceof Error ? error.message : 'failed'}`);
    } finally {
      setSaving(false);
    }
  }

  async function handleKnowledgeUpload() {
    if (!knowledgeFile) {
      return;
    }
    setSaving(true);
    try {
      await uploadKnowledgeFile(knowledgeFile, knowledgeTitle);
      setKnowledgeTitle('');
      setKnowledgeFile(null);
      const updated = await getKnowledgeItems();
      setKnowledgeItems(updated.items || []);
    } finally {
      setSaving(false);
    }
  }

  async function handleKnowledgeDelete(itemId: string) {
    setSaving(true);
    try {
      await deleteKnowledgeItem(itemId);
      const updated = await getKnowledgeItems();
      setKnowledgeItems(updated.items || []);
    } finally {
      setSaving(false);
    }
  }

  async function handleLearningRefresh() {
    setSaving(true);
    try {
      const report = await getLearningReport(learningProfileId);
      setLearningReport(report);
    } finally {
      setSaving(false);
    }
  }

  const panel = {
    vision: (
      <VisionPanel form={visionForm} status={visionStatus} loading={saving} onChange={updateVision} onSave={handleVisionSave} />
    ),
    llm: (
      <LlmPanel
        form={llmForm}
        status={llmStatus}
        testStatus={llmTestStatus}
        loading={saving}
        onChange={updateLlm}
        onSave={handleLlmSave}
        onTest={handleLlmTest}
      />
    ),
    knowledge: (
      <KnowledgePanel
        title={knowledgeTitle}
        items={knowledgeItems}
        loading={saving}
        onTitleChange={setKnowledgeTitle}
        onFileChange={setKnowledgeFile}
        onUpload={handleKnowledgeUpload}
        onDelete={handleKnowledgeDelete}
      />
    ),
    learning: (
      <LearningPanel
        profileId={learningProfileId}
        report={learningReport}
        loading={saving}
        onProfileIdChange={setLearningProfileId}
        onRefresh={handleLearningRefresh}
      />
    ),
  }[section];

  return (
    <AppShell
      title="Settings"
      sectionLabel="Configuration Desk"
      sidebar={<SettingsNav section={section} onChange={setSection} />}
      main={panel}
      aside={
        <Panel eyebrow="Status" title="Operator Notes">
          <div className="stack">
            <StatusBadge tone={loading ? 'warning' : 'success'}>{loading ? 'Loading' : 'Ready'}</StatusBadge>
            <p className="status-copy">
              Keep runtime URLs and models aligned with the same provider family so OCR and LLM testing stays predictable.
            </p>
            <p className="status-copy">Save configuration here before returning to the live console.</p>
          </div>
        </Panel>
      }
    />
  );
}
