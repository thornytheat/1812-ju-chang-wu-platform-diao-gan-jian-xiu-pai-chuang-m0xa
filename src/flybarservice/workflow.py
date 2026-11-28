from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import flybar_CLASSIFICATION, flybar_BASE_CAPACITY, flybar_AREA_NAMES
from .rigging_sheet.service import flybar_reconcile_delivery
from .flybar_history.contracts import flybar_Clock
from .flybar_history.service import flybar_for_decision, flybar_revision_chain, flybar_embargo_audit, flybar_clock_diagnostics, flybar_cutoff_comparison
from .winch_signals.service import flybar_learn_geometry, flybar_signal_row, flybar_support_check, flybar_perturbation_paths, flybar_feature_quality, flybar_summarize_feature_flags
from .inspection_fit.service import flybar_fit, flybar_paired, flybar_local_sensitivity, flybar_measurement_uncertainty, flybar_grouped_fit_effects, flybar_attribution_breakdown, flybar_scored_revisions, flybar_low_high_accounts
from .curtain_replay.service import flybar_calibrate, flybar_evaluate, flybar_benchmark, flybar_audit_residuals, flybar_reliability_points, flybar_choose_operating_threshold
from .curtain_replay.area_bands import flybar_area_band_policy
from .rigging_shift.service import flybar_watch, flybar_conditional_population, flybar_isolate_mix, flybar_paired_historical_reasons, flybar_observable_shift_alerts
from .rehearsal_gate.service import flybar_build_plan, flybar_judge, flybar_affected, flybar_reserve_sensitivity, flybar_availability_impact
from .rigging_protocol.service import flybar_fingerprint

flybar_DATA = Path(__file__).resolve().parents[2]/'sample_data'
flybar_DEFAULT_INPUT = flybar_DATA/'flybarservice-business-export.csv'
flybar_DEFAULT_CLOCK = flybar_DATA/'decision-window.json'


class Session:
    def __init__(self, source=flybar_DEFAULT_INPUT, specification=flybar_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = flybar_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = flybar_reconcile_delivery(payload)
        self.replay = flybar_for_decision(self.source.rows,self.clock)
        flybar_training = tuple(flybar_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(flybar_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(flybar_signal_row(row) for row in self.replay.audit.booked)
        self.training = flybar_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:flybar_signal_row(row) for row in self.replay.live}
        self.geometry = flybar_learn_geometry(flybar_training)
        self.model = flybar_fit(flybar_training)
        self.calibration = flybar_calibrate(flybar_paired(self.model,cal_rows),flybar_CLASSIFICATION)
        baseline = flybar_benchmark([row.target for row in flybar_training if not row.censored],flybar_CLASSIFICATION)
        self.validation = flybar_evaluate(flybar_paired(self.model,audit_rows),self.calibration,baseline,flybar_CLASSIFICATION)
        # 用同一批留出样本复核全场区间与各分区区间，决定每个分区获准启用的时长区间。
        self.area_policy = flybar_area_band_policy(
            flybar_paired(self.model,audit_rows), flybar_paired(self.model,cal_rows),
            self.calibration, flybar_CLASSIFICATION, flybar_AREA_NAMES)
        self.shift = flybar_watch(flybar_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(flybar_judge(ticket,self.live_signals[ticket.reference],
                                      self.area_policy.mapping_for(ticket.area),
                                      flybar_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in flybar_training}),self.model)
                                for ticket in self.replay.live)
        self.data_key = flybar_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),
                                     'area_bands':self.area_policy.public(),'policy':'flybarservice-2'})

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':flybar_embargo_audit(self.replay),'validation':self.validation.public(),
                'area_band_policy':self.area_policy.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = flybar_paired(self.model,self.audit)
        return {'timeline':flybar_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':flybar_feature_quality(self.training,self.geometry),
                'training_residuals':flybar_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':flybar_low_high_accounts(self.model,incoming),
                'shift_alerts':flybar_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':flybar_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':flybar_audit_residuals(evaluation,self.calibration),
                'reliability':flybar_reliability_points(evaluation,self.calibration),
                'operating_threshold':flybar_choose_operating_threshold(flybar_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':flybar_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':flybar_scored_revisions(self.model,self.audit),
                'conditional_drift':flybar_conditional_population(self.shift,self.training,incoming),
                'composition':flybar_isolate_mix(self.training,incoming),
                'capacity_sensitivity':flybar_reserve_sensitivity(self.candidates,flybar_BASE_CAPACITY,()),
                'area_impact':flybar_availability_impact(self.candidates,flybar_BASE_CAPACITY),
                'area_band_policy':self.area_policy.public()}

    def preview(self, capacity=flybar_BASE_CAPACITY, unavailable=()):
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable))}
        plan = flybar_build_plan(self.candidates,capacity,scenario['unavailable'])
        key = flybar_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=flybar_BASE_CAPACITY, unavailable=()):
        key,plan,scenario = self.preview(capacity,unavailable)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[flybar_item.public() for flybar_item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference):
        source = self.by_reference[reference]
        ticket = next(flybar_item for flybar_item in self.candidates if flybar_item.reference==reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':flybar_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':flybar_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':flybar_measurement_uncertainty(self.model,flybar_perturbation_paths(source,self.geometry)),
                'importance':flybar_attribution_breakdown(self.model,self.live_signals[reference]),
                'cutoff_transition':flybar_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(flybar_item) for flybar_item in self.source.rejected]

    def difference(self, capacity, unavailable):
        before = self.preview()[1]
        after = self.preview(capacity,unavailable)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':flybar_affected(before,after)}
