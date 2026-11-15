/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

/** EDUagent 固定为教育行业，保留原行业接口以兼容资讯和采购页面。 */
import { proxy } from 'valtio'

export interface IndustryConfig {
  id: string
  name: string
  description: string
  newsKeywords: string[]
  biddingKeywords: string[]
  researchKeywords: string[]
}

export const EDUCATION_INDUSTRY: IndustryConfig = {
  id: 'education',
  name: '教育行业',
  description: '聚焦教育政策、教育数字化、智慧校园与教育技术，提供资讯检索、资料分析和研究报告。',
  newsKeywords: [
    '教育部 政策',
    '教育数字化',
    '人工智能 教育',
    '智慧校园',
    '职业教育 政策',
    '高等教育 改革',
    '教育科技',
    '数字教育资源',
  ],
  biddingKeywords: [
    '教育信息化',
    '智慧校园',
    '学校 教学设备',
    '教育数字化',
    '在线教学平台',
    '数字教育资源',
  ],
  researchKeywords: ['教育行业', '教育数字化', '智慧校园', '教育技术'],
}

export const INDUSTRY_CONFIGS: IndustryConfig[] = [EDUCATION_INDUSTRY]
export const EDUCATION_ASSISTANT_NAME = `${EDUCATION_INDUSTRY.name}助手`

export interface IndustryState {
  currentIndustryId: string
  industries: IndustryConfig[]
}

// 旧版本可能保存了其他行业；初始化时直接归一，避免请求沿用旧行业 ID。
const persistEducationIndustry = () => {
  if (typeof window === 'undefined') return
  try {
    localStorage.setItem('selected_industry_id', EDUCATION_INDUSTRY.id)
  } catch {
    // 禁止本地存储时，内存中的教育主题仍可正常使用。
  }
}

persistEducationIndustry()

export const industryState = proxy<IndustryState>({
  currentIndustryId: EDUCATION_INDUSTRY.id,
  industries: INDUSTRY_CONFIGS,
})

export const getCurrentIndustry = (): IndustryConfig => EDUCATION_INDUSTRY

// 保留旧调用接口；EDUagent 不提供其他行业，任何输入都归一为教育。
export const setCurrentIndustry = (_industryId: string) => {
  void _industryId
  industryState.currentIndustryId = EDUCATION_INDUSTRY.id
  persistEducationIndustry()
}

export const getIndustryOptions = () => [{
  value: EDUCATION_INDUSTRY.id,
  label: EDUCATION_INDUSTRY.name,
  description: EDUCATION_INDUSTRY.description,
}]
