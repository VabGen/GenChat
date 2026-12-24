export type KnowledgeDomainType = "tnpa" | "style_exemplar" | "reference";
export type KnowledgeLifecycleStatus =
  | "draft"
  | "active"
  | "deprecated"
  | "archived";

export interface AclPolicy {
  is_public: boolean;
  allowed_departments: string[];
  allowed_roles: string[];
  required_clearance: number;
}

export interface DocumentStyleProfile {
  font_family: string;
  font_size_pt: number;
  line_spacing: number;
  margins_mm: number[];
  tone: string;
  header_template: string;
  salutation_pattern: string;
  signoff_pattern: string;
  formatting_rules: string[];
}

export interface KnowledgeCollection {
  id: string;
  name: string;
  domain_type: KnowledgeDomainType;
  owner_id: string;
  description: string;
  acl: AclPolicy;
  created_at: string;
}

export interface KnowledgeDocument {
  id: string;
  collection_id: string;
  attachment_id: string;
  title: string;
  domain_type: KnowledgeDomainType;
  owner_id: string;
  doc_number: string | null;
  version: number;
  status: KnowledgeLifecycleStatus;
  effective_from: string | null;
  effective_to: string | null;
  supersedes_document_id: string | null;
  acl: AclPolicy;
  style_profile: DocumentStyleProfile | null;
  created_at: string;
  updated_at: string;
}

export interface CreateCollectionPayload {
  name: string;
  domain_type: KnowledgeDomainType;
  description: string;
  acl: AclPolicy;
}
