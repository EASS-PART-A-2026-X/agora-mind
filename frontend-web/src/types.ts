export type ItemInput = {
  name: string;
  unit: string;
  unit_label: string;
  direction: string;
  start_value: number;
  target_value: number;
  walk_away_value: number;
};
export type Item = ItemInput & { id: number; position: number };
export type ScenarioInput = {
  title: string;
  kind: string;
  kind_label: string;
  counterpart: string;
  context: string;
  difficulty: string;
  meeting_at: string | null;
  counterpart_role: string;
  counterpart_traits: string[];
  items: ItemInput[];
};
export type Scenario = Omit<ScenarioInput, "items"> & {
  id: number;
  items: Item[];
  is_example: boolean;
  created_at: string;
};
export type Argument = {
  id: number;
  scenario_id: number;
  text: string;
  priority: string;
};
export type Offer = { item_id: number; value: number; above_floor: boolean };
export type Round = {
  id: number;
  number: number;
  user_message: string;
  counterpart_message: string | null;
  counterpart_offer: Offer[];
  reply_source: string;
  assessment: string;
  argument_strength: string | null;
  argument_moved: boolean;
};
export type Attempt = {
  id: number;
  scenario_id: number;
  status: string;
  parent_attempt_id: number | null;
  forked_at_round: number | null;
  created_at: string;
  closed_at: string | null;
  rounds: Round[];
  rounds_used: number;
  max_rounds: number;
};
export type Outcome = Item & {
  agreed: number | null;
  above_floor: boolean | null;
  hidden_limit: number;
  verdict: string;
  gap_to_limit: number | null;
  target_was_reachable: boolean;
  item_id: number;
};
export type Feedback = {
  rounds: { number: number; tactic: string; note: string }[];
  strengths: string[];
  missed: string[];
  next_try: string;
  model: string;
};
export type Summary = {
  tries: number;
  closed_tries: number;
  argument_count: number;
  best: {
    item_id: number;
    value: number | null;
    above_floor: boolean | null;
  }[];
  steps: Record<string, boolean>;
  ready_steps: number;
};
export type Health = {
  status: string;
  ai_service: { available: boolean; model: string | null; reason?: string };
};
export type Profile = { display_name: string; avatar: string };
export type Labels = { kind_labels: string[]; unit_labels: string[] };
