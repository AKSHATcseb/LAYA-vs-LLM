"""
build_gold_250_dataset.py
~~~~~~~~~~~~~~~~~~~~~~~~~
Generates a curated, balanced 250-requirement Human Gold Dataset for evaluating
Pure LLM vs Hybrid LAYA decision pipelines under ISO/IEC/IEEE 29148:2018.

Composition:
- Total requirements: Exactly 250
- Defective Requirements: 125 (50.0%)
  * 40 Ambiguity (subjective descriptors, vague adverbs)
  * 40 Non-Singularity (compound clauses, multiple independent actions)
  * 25 Incompleteness / Missing boundary conditions
  * 20 Contextual Traps (glossary-backed definitions to test Layer 2 false-positive filtering)
- Clean Requirements: 125 (50.0%)
  * High-quality, bounded, singular, standard "shall" statements across all 15 domains.

Outputs:
1. `human_gold_benchmark_250.xlsx` (Styled Microsoft Excel Workbook)
2. `human_gold_benchmark_250.csv`  (Raw CSV for pipeline execution)
3. `human_gold_benchmark_250.json` (Structured JSON benchmark for evaluate_srs.py)
"""

import csv
import json
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# 1. Project Domain Map
PROJECT_DOMAINS = {
    "1_FROG": "Gesture Recognition / Computer Vision",
    "2_SMIRK": "Autonomous Driving / ML Safety-Critical Control",
    "3_ONEM": "IoT & Machine-to-Machine Standardized Services",
    "4_UIC": "Railway Telecommunications (EIRENE Radio Standard)",
    "5_EVLA": "Radio Astronomy High-Speed Correlator Backend",
    "6_MEC": "Telecommunications Edge Infrastructure (ETSI MEC)",
    "7_CONTROL": "Industrial Embedded Real-Time Motion Control",
    "8_ROBOTICS": "Embedded Actuation & Medical Robotics",
    "9_MONITOR": "Critical Environmental & Hardware Monitoring",
    "10_AVIONICS": "Spacecraft & Aviation Guidance Subsystem",
    "11_MEDICAL": "Medical Diagnostic & Infusion Firmware",
    "12_CPS": "Distributed Cyber-Physical Power Distribution",
    "13_ONTO": "Circular Economy Ontological Knowledge Graph",
    "14_GATEWAY": "High-Security Network Perimeter Gateway",
    "15_DATA": "Cloud Enterprise Financial Data Processing",
}

def build_dataset_records():
    records = []

    # =========================================================================
    # PART 1: DEFECTIVE REQUIREMENTS (125 ITEMS)
    # =========================================================================

    # --- 1.1 AMBIGUITY (40 items) ---
    ambiguity_items = [
        ("1_FROG", "The gesture recognizer shall quickly poll glove sensor telemetry during movement.", "quickly", "Unambiguity", "Subjective adverb 'quickly' is not quantifiable. Missing bounded rate (e.g. 60 Hz).", "The gesture recognizer shall poll glove sensor telemetry at a sampling rate of 60 Hz during movement."),
        ("1_FROG", "The user interface shall be clean and intuitively structured for all operators.", "clean and intuitively structured", "Unambiguity", "Subjective descriptors cannot be objectively verified or tested.", "The user interface shall present all primary navigation controls within a maximum of 2 clicks from the main menu."),
        ("1_FROG", "The recognition engine shall process input gestures with minimal latency.", "minimal latency", "Unambiguity", "'Minimal latency' is an unmeasurable comparative. Needs strict upper bound in ms.", "The recognition engine shall process input gestures with a maximum latency of 150 milliseconds."),
        ("1_FROG", "The glove calibration procedure shall be user-friendly and convenient.", "user-friendly and convenient", "Unambiguity", "Vague qualitative adjectives lacking acceptance criteria.", "The glove calibration procedure shall complete in no more than 3 user prompts."),
        ("2_SMIRK", "When an obstacle is detected in the travel corridor, the controller shall initiate braking promptly.", "promptly", "Unambiguity", "'Promptly' is ambiguous in safety-critical autonomous braking.", "When an obstacle is detected in the travel corridor, the controller shall initiate emergency service braking within 200 milliseconds."),
        ("2_SMIRK", "The camera perception pipeline shall provide sufficiently accurate bounding boxes in poor lighting.", "sufficiently accurate", "Unambiguity", "Vague qualifier. Missing IoU (Intersection over Union) threshold and mAP metric.", "The camera perception pipeline shall provide bounding boxes with an Intersection over Union (IoU) of at least 0.75 under ambient illuminance above 5 lux."),
        ("2_SMIRK", "The obstacle distance estimator shall compute depth with reasonable precision.", "reasonable precision", "Unambiguity", "Imprecise qualifier. Must specify allowable margin of error (e.g. +/- 5%).", "The obstacle distance estimator shall compute depth with an absolute error not exceeding +/- 5% for ranges up to 50 meters."),
        ("2_SMIRK", "Telemetry logging frequency shall be adjusted as appropriate during track maneuvers.", "as appropriate", "Unambiguity", "Undefined conditional clause 'as appropriate' leaves behavior non-deterministic.", "Telemetry logging frequency shall increase from 1 Hz to 20 Hz whenever lateral acceleration exceeds 0.2g."),
        ("3_ONEM", "The M2M gateway shall transmit buffered IoT telemetry within a reasonable timeframe.", "within a reasonable timeframe", "Unambiguity", "Undefined timeframe prevents SLA and conformance validation.", "The M2M gateway shall transmit buffered IoT telemetry within 500 milliseconds of network restoration."),
        ("3_ONEM", "Resource creation requests with high payload volume shall be handled gracefully.", "handled gracefully", "Unambiguity", "Ambiguous idiom 'handled gracefully' lacks specific HTTP/CoAP response code.", "Resource creation requests exceeding 1 MB shall be rejected with HTTP 413 Payload Too Large within 100 milliseconds."),
        ("3_ONEM", "The AE subscription notification mechanism shall operate with high throughput.", "high throughput", "Unambiguity", "Subjective performance claim. Requires messages-per-second metric.", "The AE subscription notification mechanism shall deliver at least 1,000 notifications per second under peak load."),
        ("3_ONEM", "Security credentials shall be updated regularly across all field nodes.", "regularly", "Unambiguity", "Vague interval descriptor. Requires concrete calendar or elapsed hour periodicity.", "Security credentials shall be rotated every 30 days across all field nodes."),
        ("4_UIC", "The cab radio shall immediately pre-empt non-safety voice calls upon emergency call receipt.", "immediately", "Unambiguity", "Subjective adverb 'immediately'. ISO 29148 requires an explicit maximum latency in ms.", "The cab radio shall pre-empt lower priority voice calls within 100 milliseconds upon initiation of a Railway Emergency Call."),
        ("4_UIC", "The driver-machine interface display shall ensure adequate contrast in direct sunlight.", "adequate contrast", "Unambiguity", "Undefined subjective quality 'adequate contrast'. Needs photometric ratio.", "The driver-machine interface display shall maintain a minimum contrast ratio of 10:1 under direct ambient illumination of 10,000 lux."),
        ("4_UIC", "Audio alarm tones for collision warnings shall be sufficiently loud in the locomotive cab.", "sufficiently loud", "Unambiguity", "Undefined sound level. Requires decibel SPL measurement relative to cab noise.", "Audio alarm tones for collision warnings shall emit at a sound pressure level of at least 85 dBA measured at the driver's head position."),
        ("4_UIC", "Network handovers between base stations shall execute seamlessly during high-speed transit.", "seamlessly", "Unambiguity", "Colloquial term 'seamlessly' lacks bounded packet loss and interruption duration.", "Network handovers between base stations shall complete with voice service interruption not exceeding 150 milliseconds at train speeds up to 350 km/h."),
        ("5_EVLA", "The correlator baseline processor shall synchronize antenna feeds with minimal phase jitter.", "minimal phase jitter", "Unambiguity", "Vague engineering descriptor. Must specify root-mean-square phase deviation in picoseconds.", "The correlator baseline processor shall synchronize antenna feeds with root-mean-square phase jitter not exceeding 0.5 picoseconds."),
        ("5_EVLA", "Data dump rates to archival storage shall be fast enough to avoid FIFO buffer overflow.", "fast enough", "Unambiguity", "Ambiguous comparative phrase. Must specify sustained write throughput in GB/s.", "Data dump rates to archival storage shall sustain a minimum write throughput of 2.5 GB/s to prevent FIFO buffer overflow."),
        ("6_MEC", "Edge application pods shall instantiate rapidly upon user location migration.", "rapidly", "Unambiguity", "Subjective adverb 'rapidly'. Requires container cold-start ceiling in seconds.", "Edge application pods shall complete initialization and health checks within 3.0 seconds upon user location migration."),
        ("6_MEC", "Traffic steering rules across the user plane shall reconfigure promptly upon policy update.", "promptly", "Unambiguity", "Vague timing constraint. Requires rule commit latency.", "Traffic steering rules across the user plane shall take effect within 50 milliseconds of policy update reception."),
        ("7_CONTROL", "The servo drive shall respond quickly to torque setpoint changes.", "quickly", "Unambiguity", "Vague descriptor. Must specify step-response rise time in milliseconds.", "The servo drive shall achieve 90% of requested torque setpoint within 5 milliseconds of command arrival."),
        ("7_CONTROL", "Braking deceleration shall feel smooth to prevent mechanical jerk.", "feel smooth", "Unambiguity", "Human sensory claim 'feel smooth'. Must be specified as bounded derivative of acceleration (jerk in m/s^3).", "Braking deceleration shall limit maximum jerk to 1.5 m/s^3 throughout the braking cycle."),
        ("8_ROBOTICS", "The robotic arm end-effector shall position surgical tools with high accuracy.", "high accuracy", "Unambiguity", "Vague accuracy descriptor. Requires spatial tolerance in millimeters or micrometers.", "The robotic arm end-effector shall position surgical tools with a spatial repeatability error not exceeding +/- 0.1 millimeters."),
        ("8_ROBOTICS", "Joint velocity shall be kept at a safe level during collaborative human presence.", "safe level", "Unambiguity", "Undefined 'safe level'. ISO 10218 requires concrete speed and separation monitoring limits.", "Joint velocity shall not exceed 250 mm/s whenever a human operator is detected within the collaborative workspace."),
        ("9_MONITOR", "The temperature sensor shall report thermal surges in a timely fashion.", "in a timely fashion", "Unambiguity", "Vague temporal idiom. Requires telemetry interval and alarm trigger threshold.", "The temperature sensor shall transmit an alarm packet within 50 milliseconds of detecting a temperature rate-of-rise exceeding 2 deg C/second."),
        ("9_MONITOR", "The hardware watchdog timer shall reset the controller when system health degrades.", "health degrades", "Unambiguity", "Ambiguous state condition. Requires exact missing heartbeat count or timeout in ms.", "The hardware watchdog timer shall reset the controller if no heartbeat pulse is received within 500 milliseconds."),
        ("10_AVIONICS", "The spacecraft star tracker shall acquire attitude lock quickly after booster separation.", "quickly", "Unambiguity", "Subjective timing qualifier. Requires maximum acquisition time in seconds.", "The spacecraft star tracker shall acquire 3-axis attitude lock within 12 seconds following booster separation."),
        ("10_AVIONICS", "Radiation-induced bit flips in critical registers shall be corrected swiftly.", "swiftly", "Unambiguity", "Vague adverb. Requires clock cycle or microsecond boundary for EDAC correction.", "Single-bit errors in critical registers shall be corrected by EDAC hardware within 2 clock cycles of detection."),
        ("11_MEDICAL", "The infusion pump shall deliver bolus medication at a comfortable infusion rate.", "comfortable infusion rate", "Unambiguity", "Subjective adjective 'comfortable'. Requires flow rate in mL/hr with bounded variance.", "The infusion pump shall deliver bolus medication at a programmed rate between 0.1 mL/hr and 100 mL/hr with volumetric accuracy of +/- 5%."),
        ("11_MEDICAL", "Occlusion pressure thresholds shall be detected reliably before line rupture occurs.", "detected reliably", "Unambiguity", "Ambiguous reliability claim without concrete pressure limit in psi or kPa.", "The infusion pump shall trigger an occlusion alarm and halt pumping within 200 milliseconds of upstream pressure exceeding 15 psi."),
        ("12_CPS", "Substation feeder breakers shall isolate fault currents as fast as possible.", "as fast as possible", "Unambiguity", "Vague superlative 'as fast as possible'. Must specify trip time in cycles or ms.", "Substation feeder breakers shall open and interrupt fault current within 3 electrical cycles (50 milliseconds at 60 Hz)."),
        ("12_CPS", "Smart meter aggregate consumption data shall be synchronized periodically.", "periodically", "Unambiguity", "Indeterminate frequency. Requires explicit polling schedule.", "Smart meter aggregate consumption data shall be collected and synchronized at 15-minute intervals."),
        ("13_ONTO", "Waste material classifications in the knowledge graph shall be reasonably fine-grained.", "reasonably fine-grained", "Unambiguity", "Subjective quality attribute. Requires taxonomy depth level or European Waste Code compliance.", "Waste material classifications shall adhere to 6-digit European Waste Catalogue (EWC) code granularity."),
        ("13_ONTO", "SPARQL query responses shall be returned without unnecessary delay.", "without unnecessary delay", "Unambiguity", "Vague temporal phrasing. Requires 95th-percentile response time SLA.", "SPARQL query responses across the circular economy knowledge graph shall complete within 2.0 seconds for 95% of queries."),
        ("14_GATEWAY", "The perimeter firewall shall inspect incoming packet headers with high efficiency.", "high efficiency", "Unambiguity", "Vague performance phrase. Requires packets-per-second or gigabits-per-second metric.", "The perimeter firewall shall inspect incoming packet headers sustaining a throughput of 10 Gbps without packet dropping."),
        ("14_GATEWAY", "Intrusion prevention signatures shall be refreshed frequently.", "frequently", "Unambiguity", "Vague recurrence interval. Requires defined cron schedule.", "Intrusion prevention signature definitions shall be automatically synchronized and updated every 4 hours from the threat intelligence feed."),
        ("15_DATA", "The bank ledger shall process account transfer batches with minimal delay.", "minimal delay", "Unambiguity", "Undefined delay. Requires concrete batch commit SLA in seconds.", "The bank ledger shall complete posting of account transfer batches of up to 10,000 transactions within 5 seconds."),
        ("15_DATA", "Customer notification messages shall be formatted in an appropriate manner.", "in an appropriate manner", "Unambiguity", "Subjective qualifier 'appropriate manner'. Must specify communication channel and schema.", "Customer transfer confirmation notifications shall be dispatched via SMS and email within 10 seconds of batch settlement."),
        ("15_DATA", "High-frequency balance inquiries shall be cached effectively to avoid backend load.", "effectively", "Unambiguity", "Vague adverb 'effectively'. Requires cache hit ratio or time-to-live parameter.", "Account balance inquiries shall be served from an in-memory cache with a Time-To-Live (TTL) of 30 seconds."),
        ("15_DATA", "Financial audit reports shall be archived securely for a prolonged period.", "prolonged period", "Unambiguity", "Undefined legal duration. ISO 29148 requires concrete retention years and encryption standard.", "Financial audit reports shall be encrypted using AES-256 and retained in write-once archival storage for 7 years."),
    ]

    for idx, (proj, text, excerpt, iso_attr, rationale, refined) in enumerate(ambiguity_items, start=1):
        records.append({
            "Req_ID": f"GOLD-DEF-{idx:03d}",
            "Project_Origin": proj,
            "Domain_Area": PROJECT_DOMAINS.get(proj, "Industrial Software Systems"),
            "Requirement_Text": text,
            "Has_Defect": "YES",
            "Defect_Category": "Ambiguity",
            "Problematic_Excerpt": excerpt,
            "ISO_29148_Violation": iso_attr,
            "Context_Glossary": f"Governed by {proj} domain constraints and ISO/IEC/IEEE 29148:2018.",
            "Expected_Refined_Text": refined,
            "Annotator_Rationale": rationale,
        })

    # --- 1.2 NON-SINGULARITY (40 items) ---
    singularity_items = [
        ("1_FROG", "Gestures are the entities which shall be modeled as well as recognized by the FROG project.", "modeled as well as recognized", "Singularity", "Compound predicate combining modeling and recognition into a single requirement. Violates singularity.", "The FROG recognition engine shall classify incoming glove gesture streams against predefined gesture models."),
        ("1_FROG", "The system shall classify hand gestures and shall also update visual feedback if applicable.", "classify hand gestures and shall also update visual feedback", "Singularity", "Combines two independent functional obligations (classification and visual UI rendering).", "The system shall classify hand gestures within 100 milliseconds of gesture completion."),
        ("1_FROG", "The glove interface shall stream accelerometer readings and shall also manage battery power states.", "stream accelerometer readings and shall also manage", "Singularity", "Conjoins sensor telemetry streaming with power management control.", "The glove interface shall stream 3-axis accelerometer readings at 100 Hz."),
        ("1_FROG", "The evaluation module shall calculate accuracy scores and generate printable PDF training certificates.", "calculate accuracy scores and generate printable PDF", "Singularity", "Combines analytical computation with document generation functionality.", "The evaluation module shall compute overall gesture accuracy scores upon completion of each training trial."),
        ("2_SMIRK", "The system shall ingest sensor readings and shall also transmit telemetry to ground control.", "ingest sensor readings and shall also transmit telemetry", "Singularity", "Combines sensor ingestion with external radio telemetry transmission.", "The system shall ingest camera and lidar sensor frames at a synchronized rate of 30 Hz."),
        ("2_SMIRK", "The safety supervisor shall monitor heartbeat pulses and initiate fail-safe brake clamping when missing.", "monitor heartbeat pulses and initiate fail-safe brake clamping", "Singularity", "Combines continuous monitoring loop with emergency actuation trigger.", "The safety supervisor shall check controller heartbeat pulses at an interval of 10 milliseconds."),
        ("2_SMIRK", "The perception pipeline shall detect track obstacles and classify track surface rail dampness.", "detect track obstacles and classify track surface rail dampness", "Singularity", "Conjoins obstacle detection with environmental rail surface condition classification.", "The perception pipeline shall detect obstacles exceeding 0.5 meters in height within the clearance envelope."),
        ("2_SMIRK", "The diagnostic recorder shall save fault logs locally and synchronize them with cloud servers.", "save fault logs locally and synchronize them with cloud servers", "Singularity", "Combines local persistent disk write with cloud network synchronization.", "The diagnostic recorder shall write critical fault logs to non-volatile local storage within 20 milliseconds."),
        ("3_ONEM", "The CSE shall validate access rights tokens and verify payload schema compliance upon request arrival.", "validate access rights tokens and verify payload schema compliance", "Singularity", "Conjoins authentication/authorization check with payload structural validation.", "The CSE shall validate token signature and permissions prior to dispatching resource requests."),
        ("3_ONEM", "The M2M platform shall notify subscribed entities and update subscriber billing records.", "notify subscribed entities and update subscriber billing records", "Singularity", "Combines event notification dispatch with monetization billing transaction.", "The M2M platform shall dispatch webhook event notifications to registered subscriber endpoints."),
        ("3_ONEM", "The node shall discover nearby mesh neighbors and negotiate dynamic routing keys.", "discover nearby mesh neighbors and negotiate dynamic routing keys", "Singularity", "Conjoins network topology discovery with cryptographic key negotiation.", "The node shall broadcast neighbor discovery beacons every 5 seconds on the local RF channel."),
        ("3_ONEM", "The application entity shall register with the gateway and request dynamic group memberships.", "register with the gateway and request dynamic group memberships", "Singularity", "Combines entity registration handshake with group resource provisioning.", "The application entity shall transmit an initial registration request containing its unique AE-ID."),
        ("4_UIC", "The cab radio shall register with the GSM-R network and verify SIM subscriber identity.", "register with the GSM-R network and verify SIM subscriber identity", "Singularity", "Conjoins cellular network attachment with cryptographic SIM credential verification.", "The cab radio shall initiate GSM-R network cell attachment upon power-up."),
        ("4_UIC", "The train terminal shall display active speed restrictions and sound an overspeed warning.", "display active speed restrictions and sound an overspeed warning", "Singularity", "Combines visual graphic rendering with acoustic alarm generation.", "The train terminal shall render active civil speed restrictions on the driver display."),
        ("4_UIC", "The driver console shall display train velocity and log wheel slip telemetry to the event recorder.", "display train velocity and log wheel slip telemetry", "Singularity", "Combines human driver display rendering with persistent black-box event logging.", "The driver console shall update train speed visualization every 200 milliseconds."),
        ("4_UIC", "The radio module shall support point-to-point voice calls and broadcast group emergency announcements.", "support point-to-point voice calls and broadcast group emergency", "Singularity", "Combines duplex point-to-point calling with multicast emergency broadcasting.", "The radio module shall support point-to-point full-duplex voice calls conforming to UIC 612."),
        ("5_EVLA", "The delay module shall calculate geometric delay polynomials and apply phase rotator corrections.", "calculate geometric delay polynomials and apply phase rotator corrections", "Singularity", "Conjoins trajectory mathematical modeling with digital signal phase compensation.", "The delay module shall compute geometric delay polynomial coefficients at a rate of 100 Hz."),
        ("5_EVLA", "The spectral baseline engine shall compute cross-power spectra and format output FITS files.", "compute cross-power spectra and format output FITS files", "Singularity", "Combines high-speed hardware signal correlation with astronomical file serialization.", "The spectral baseline engine shall calculate cross-power correlation spectra for all active antenna baselines."),
        ("6_MEC", "The MEC host shall authenticate client edge certificates and allocate virtual GPU resources.", "authenticate client edge certificates and allocate virtual GPU", "Singularity", "Conjoins security credential authentication with infrastructure virtualization resource allocation.", "The MEC host shall validate client TLS certificate authority chains before admitting service requests."),
        ("6_MEC", "The application orchestrator shall monitor pod memory usage and rebalance edge workloads across zones.", "monitor pod memory usage and rebalance edge workloads", "Singularity", "Combines telemetry monitoring with multi-zone cluster rebalancing.", "The application orchestrator shall sample container memory consumption every 1 second."),
        ("7_CONTROL", "The axis controller shall compute trajectory interpolation and command pulse-width modulation signals.", "compute trajectory interpolation and command pulse-width modulation", "Singularity", "Conjoins trajectory planning interpolation with low-level PWM hardware actuation.", "The axis controller shall calculate cubic spline trajectory interpolation points at 1 kHz."),
        ("7_CONTROL", "The safety relay shall disconnect motor bus power and activate mechanical friction brakes.", "disconnect motor bus power and activate mechanical friction brakes", "Singularity", "Combines electrical inverter isolation with pneumatic mechanical brake actuation.", "The safety relay shall de-energize the main motor contactor within 10 milliseconds of E-stop actuation."),
        ("8_ROBOTICS", "The surgical console shall track surgeon hand motions and apply vibration damping filters.", "track surgeon hand motions and apply vibration damping filters", "Singularity", "Combines kinematic motion tracking with digital signal filtering.", "The surgical console shall sample surgeon hand controller 6-DOF coordinates at 500 Hz."),
        ("8_ROBOTICS", "The robotic base shall navigate to docking stations and report battery charge state.", "navigate to docking stations and report battery charge state", "Singularity", "Conjoins autonomous path navigation with battery power reporting.", "The robotic base shall compute obstacle-free trajectories to designated charging docking stations."),
        ("9_MONITOR", "The environmental unit shall measure ambient humidity and trigger ventilation damper motors.", "measure ambient humidity and trigger ventilation damper motors", "Singularity", "Combines environmental sensing with electromechanical actuator control.", "The environmental unit shall measure relative humidity every 10 seconds with +/- 2% accuracy."),
        ("9_MONITOR", "The monitoring service shall plot real-time temperature curves and send SMS alerts to technicians.", "plot real-time temperature curves and send SMS alerts", "Singularity", "Combines UI data visualization with external SMS telecommunication dispatch.", "The monitoring service shall update the real-time temperature graph on the operator dashboard at 1 Hz."),
        ("10_AVIONICS", "The flight computer shall calculate orbital burn vectors and command reaction control thruster valves.", "calculate orbital burn vectors and command reaction control thruster", "Singularity", "Combines guidance navigation mathematics with physical thruster solenoid valve firing.", "The flight computer shall calculate orbital correction delta-V velocity vectors at 10 Hz."),
        ("10_AVIONICS", "The telemetry unit shall encrypt flight sensor logs and transmit radio downlink frames.", "encrypt flight sensor logs and transmit radio downlink frames", "Singularity", "Conjoins cryptographic payload encryption with RF modulation and transmission.", "The telemetry unit shall encrypt stored sensor frames using AES-256 in GCM mode."),
        ("11_MEDICAL", "The patient monitor shall measure SpO2 saturation and calculate pulse rate variability metrics.", "measure SpO2 saturation and calculate pulse rate variability", "Singularity", "Combines primary physiological sensing with secondary statistical trend derivation.", "The patient monitor shall calculate peripheral blood oxygen saturation (SpO2) at 1 Hz."),
        ("11_MEDICAL", "The ventilator shall control inspiratory gas pressure and sound an audible apnea alarm.", "control inspiratory gas pressure and sound an audible apnea alarm", "Singularity", "Combines continuous pneumatics pressure closed-loop control with acoustic alarm triggering.", "The ventilator shall maintain target inspiratory pressure within +/- 1 cm H2O during inhalation."),
        ("12_CPS", "The substation RTU shall collect transformer oil temperatures and issue breaker trip commands.", "collect transformer oil temperatures and issue breaker trip commands", "Singularity", "Combines thermal telemetry collection with protective relay breaker trip control.", "The substation RTU shall sample transformer oil temperature sensors at 1-minute intervals."),
        ("12_CPS", "The grid frequency monitor shall compute phase angles and regulate generator governor setpoints.", "compute phase angles and regulate generator governor setpoints", "Singularity", "Conjoins synchrophasor angle calculation with turbine governor mechanical control.", "The grid frequency monitor shall calculate bus voltage phase angles at 60 samples per second."),
        ("13_ONTO", "The ingestion pipeline shall parse JSON-LD waste manifests and infer ontological recycling hierarchies.", "parse JSON-LD waste manifests and infer ontological recycling hierarchies", "Singularity", "Combines document syntax parsing with semantic ontology reasoner inference.", "The ingestion pipeline shall validate incoming JSON-LD waste manifests against the Onto-DESIDE schema."),
        ("13_ONTO", "The graph database shall execute graph analytics queries and export CSV lifecycle reports.", "execute graph analytics queries and export CSV lifecycle reports", "Singularity", "Combines internal database graph traversal with external CSV file serialization.", "The graph database shall execute path-finding queries to identify closed-loop recycling partners."),
        ("14_GATEWAY", "The perimeter proxy shall decrypt incoming SSL traffic and scan payloads for malicious malware.", "decrypt incoming SSL traffic and scan payloads for malicious malware", "Singularity", "Combines TLS cryptographic termination with deep-packet malware inspection.", "The perimeter proxy shall terminate client TLS connections and decrypt packet payloads."),
        ("14_GATEWAY", "The security appliance shall block unauthorized IP ranges and email security breach digests.", "block unauthorized IP ranges and email security breach digests", "Singularity", "Combines firewall packet-drop filtering with asynchronous administrative email generation.", "The security appliance shall drop all ingress packets originating from blacklisted IP subnets."),
        ("15_DATA", "The banking ledger shall calculate interest charges and generate monthly account statements.", "calculate interest charges and generate monthly account statements", "Singularity", "Conjoins mathematical financial calculation with periodic statement document composition.", "The banking ledger shall calculate compound interest charges on the last calendar day of each month."),
        ("15_DATA", "The payment gateway shall tokenize credit card numbers and initiate debit settlement requests.", "tokenize credit card numbers and initiate debit settlement requests", "Singularity", "Combines PCI-DSS tokenization security with interbank clearing network dispatch.", "The payment gateway shall generate a secure payment token replacing the primary account number (PAN)."),
        ("15_DATA", "The compliance monitor shall flag suspicious AML transactions and freeze affected customer accounts.", "flag suspicious AML transactions and freeze affected customer accounts", "Singularity", "Combines heuristic compliance pattern detection with immediate punitive account suspension.", "The compliance monitor shall assign risk scores to transactions exceeding $10,000 within 500 milliseconds."),
        ("15_DATA", "The settlement engine shall reconcile merchant payouts and trigger ACH wire transfers.", "reconcile merchant payouts and trigger ACH wire transfers", "Singularity", "Combines accounting ledger reconciliation with bank clearinghouse wire execution.", "The settlement engine shall reconcile daily merchant transactions against processed batches at 23:59 UTC."),
    ]

    for idx, (proj, text, excerpt, iso_attr, rationale, refined) in enumerate(singularity_items, start=41):
        records.append({
            "Req_ID": f"GOLD-DEF-{idx:03d}",
            "Project_Origin": proj,
            "Domain_Area": PROJECT_DOMAINS.get(proj, "Industrial Software Systems"),
            "Requirement_Text": text,
            "Has_Defect": "YES",
            "Defect_Category": "Non-Singularity",
            "Problematic_Excerpt": excerpt,
            "ISO_29148_Violation": iso_attr,
            "Context_Glossary": f"Governed by {proj} architecture and ISO/IEC/IEEE 29148:2018.",
            "Expected_Refined_Text": refined,
            "Annotator_Rationale": rationale,
        })

    # --- 1.3 INCOMPLETENESS & MISSING BOUNDS (25 items) ---
    incompleteness_items = [
        ("1_FROG", "The system shall store gesture recognition training profiles in persistent memory.", "store gesture recognition training profiles", "Completeness", "Missing boundary conditions: maximum profile storage capacity, file format, and persistence medium are omitted.", "The system shall store up to 50 gesture training profiles in non-volatile flash memory in JSON format."),
        ("2_SMIRK", "The obstacle detection model shall output bounding boxes for perceived hazards.", "output bounding boxes", "Completeness", "Missing boundary conditions: coordinate frame reference, confidence score threshold, and class labels are omitted.", "The obstacle detection model shall output 2D bounding boxes in camera image coordinates with classification confidence above 0.70."),
        ("2_SMIRK", "The controller shall maintain a safe separation distance behind lead trains.", "safe separation distance", "Completeness", "Missing quantifiable boundary: absolute distance in meters or time-gap in seconds is omitted.", "The controller shall maintain a minimum separation distance of at least 500 meters behind lead trains."),
        ("3_ONEM", "The M2M platform shall buffer incoming sensor payloads during network outages.", "buffer incoming sensor payloads", "Completeness", "Missing storage boundaries: buffer queue capacity (MB) and FIFO overflow policy are omitted.", "The M2M platform shall buffer up to 100 MB of sensor payloads in a FIFO queue during network disconnection."),
        ("3_ONEM", "The AE authentication service shall lock accounts after consecutive failed login attempts.", "consecutive failed login attempts", "Completeness", "Missing numerical threshold: number of failed attempts and lockout duration in minutes are omitted.", "The AE authentication service shall lock user accounts for 15 minutes after 5 consecutive failed login attempts within 10 minutes."),
        ("4_UIC", "The train cab radio shall transmit periodic location reports to the dispatcher.", "transmit periodic location reports", "Completeness", "Missing periodicity interval and required location precision.", "The train cab radio shall transmit GPS location reports every 10 seconds with positioning accuracy within 5 meters."),
        ("4_UIC", "The voice recorder shall archive emergency call audio in compliance with safety regulations.", "archive emergency call audio", "Completeness", "Missing audio format, sample rate, and statutory retention duration in days.", "The voice recorder shall archive all emergency call audio in WAV format (16-bit, 8 kHz) for a minimum of 90 days."),
        ("5_EVLA", "The antenna control unit shall slew antennas to target sky coordinates.", "slew antennas to target sky coordinates", "Completeness", "Missing operational constraints: slewing velocity limit, acceleration bounds, and pointing tolerance.", "The antenna control unit shall slew antennas at a minimum rate of 40 degrees/minute with pointing precision within 10 arcseconds."),
        ("6_MEC", "The edge platform shall migrate virtual machines to adjacent hosts during thermal alerts.", "migrate virtual machines to adjacent hosts", "Completeness", "Missing trigger temperature threshold and maximum allowable live-migration downtime.", "The edge platform shall live-migrate virtual machines to adjacent hosts with service downtime under 200 milliseconds when host temperature exceeds 85 deg C."),
        ("7_CONTROL", "The drive controller shall trigger a motor fault shutdown upon overcurrent conditions.", "upon overcurrent conditions", "Completeness", "Missing electrical threshold: overcurrent percentage above nominal rating and response timeout in ms.", "The drive controller shall trigger a motor fault shutdown within 2 milliseconds if phase current exceeds 150% of rated continuous current."),
        ("8_ROBOTICS", "The robotic joint controller shall halt motion when torque limits are exceeded.", "torque limits are exceeded", "Completeness", "Missing mechanical threshold: torque limit in Newton-meters and braking response time.", "The robotic joint controller shall engage mechanical brakes within 15 milliseconds when measured joint torque exceeds 80 Nm."),
        ("9_MONITOR", "The battery backup system shall power the control console during AC mains supply failure.", "during AC mains supply failure", "Completeness", "Missing backup duration boundary: runtime in minutes/hours and battery discharge cut-off voltage.", "The battery backup system shall power the control console at full load for a minimum of 60 minutes upon loss of AC mains input."),
        ("10_AVIONICS", "The spacecraft thermal radiator shall activate heating elements during eclipse periods.", "during eclipse periods", "Completeness", "Missing temperature setpoint: activation and deactivation temperatures in degrees Celsius.", "The spacecraft thermal radiator shall energize heating elements whenever radiator sensor temperature drops below -40 deg C."),
        ("11_MEDICAL", "The glucose monitoring sensor shall alert the patient when blood sugar levels fall.", "when blood sugar levels fall", "Completeness", "Missing medical boundary: specific hypoglycemic glucose threshold in mg/dL.", "The glucose monitoring sensor shall sound an audible alarm within 30 seconds when interstitial glucose falls below 70 mg/dL."),
        ("11_MEDICAL", "The syringe pump shall detect empty cartridge states and stop infusion.", "detect empty cartridge states", "Completeness", "Missing residual volume threshold in mL and alarm notification requirement.", "The syringe pump shall halt plunger drive and trigger an alarm when residual cartridge volume reaches 0.05 mL."),
        ("12_CPS", "The protective feeder relay shall trip during underfrequency events.", "during underfrequency events", "Completeness", "Missing electrical threshold: frequency bound in Hz and deliberate trip delay in cycles.", "The protective feeder relay shall trip the feeder breaker within 6 cycles if grid frequency drops below 59.3 Hz."),
        ("13_ONTO", "The ontology query engine shall reject invalid RDF graph triples.", "reject invalid RDF graph triples", "Completeness", "Missing validation criteria: specific W3C schema standard and error return format.", "The ontology query engine shall reject incoming RDF triples failing W3C SHACL shape validation with an HTTP 422 Unprocessable Entity code."),
        ("14_GATEWAY", "The VPN gateway shall terminate idle client tunnels.", "terminate idle client tunnels", "Completeness", "Missing timeout duration boundary: idle inactivity minutes before disconnection.", "The VPN gateway shall terminate client IPSec tunnels after 30 minutes of continuous packet inactivity."),
        ("14_GATEWAY", "The network proxy shall rate-limit incoming TCP connections from individual hosts.", "rate-limit incoming TCP connections", "Completeness", "Missing rate boundaries: connections-per-second ceiling and burst allowance.", "The network proxy shall limit incoming TCP connections to a maximum of 100 new connections per second per IP address."),
        ("15_DATA", "The banking platform shall enforce user password complexity rules.", "enforce user password complexity rules", "Completeness", "Missing password criteria: length, character classes, and dictionary check requirements.", "The banking platform shall require passwords of at least 12 characters containing uppercase, lowercase, numbers, and special symbols."),
        ("15_DATA", "The payment authorization service shall time out pending credit card transactions.", "time out pending credit card transactions", "Completeness", "Missing transaction timeout threshold in seconds and rollback action.", "The payment authorization service shall cancel and roll back transactions pending bank response after 15 seconds."),
        ("15_DATA", "Daily settlement transaction logs shall be backed up to off-site storage.", "backed up to off-site storage", "Completeness", "Missing backup schedule, encryption standard, and off-site geographic redundancy requirements.", "Daily settlement logs shall be replicated every 24 hours to an off-site datacenter located at least 100 km away using TLS 1.3 encryption."),
        ("7_CONTROL", "The CNC spindle controller shall decelerate upon detecting vibration anomalies.", "upon detecting vibration anomalies", "Completeness", "Missing vibration amplitude threshold in mm/s and deceleration profile.", "The CNC spindle controller shall decelerate to 0 RPM at 500 RPM/s when spindle vibration velocity exceeds 4.5 mm/s RMS."),
        ("10_AVIONICS", "The flight recorder shall write sensor telemetry to crash-survivable memory units.", "write sensor telemetry", "Completeness", "Missing sampling frequency, parameter list, and survivability standard (e.g. ED-112A).", "The flight recorder shall record pitch, roll, yaw, and engine status parameters at 20 Hz to an ED-112A compliant solid-state crash memory unit."),
        ("12_CPS", "The microgrid battery energy storage system shall initiate islanded mode upon utility grid loss.", "initiate islanded mode", "Completeness", "Missing transfer time boundary: maximum allowable voltage disruption in milliseconds.", "The microgrid battery storage inverter shall transition to islanded voltage source mode within 16 milliseconds of utility grid voltage loss."),
    ]

    for idx, (proj, text, excerpt, iso_attr, rationale, refined) in enumerate(incompleteness_items, start=81):
        records.append({
            "Req_ID": f"GOLD-DEF-{idx:03d}",
            "Project_Origin": proj,
            "Domain_Area": PROJECT_DOMAINS.get(proj, "Industrial Software Systems"),
            "Requirement_Text": text,
            "Has_Defect": "YES",
            "Defect_Category": "Incompleteness",
            "Problematic_Excerpt": excerpt,
            "ISO_29148_Violation": iso_attr,
            "Context_Glossary": f"Governed by {proj} operational parameters and ISO/IEC/IEEE 29148:2018.",
            "Expected_Refined_Text": refined,
            "Annotator_Rationale": rationale,
        })

    # --- 1.4 CONTEXTUAL FALSE-POSITIVE TRAPS (20 items) ---
    # These requirements look ambiguous in isolation, but have an accompanying glossary entry.
    # Ground Truth: They DO contain an isolated defect, but when grounded in context, the defect is DISCARDED!
    context_traps = [
        ("3_ONEM", "When a Vital Anomaly occurs, the system shall alert the supervisor within 2 seconds.", "Vital Anomaly", "Unambiguity", "Appears ambiguous in isolation, but Section 1.3 explicitly defines Vital Anomaly. Tests Layer 2 False-Positive Discard Efficacy.", "When a Vital Anomaly occurs, the system shall alert the supervisor within 2 seconds.", "Glossary: 'Vital Anomaly: Systolic pressure > 180 mmHg or HR < 40 bpm as specified in Medical Protocol A'."),
        ("2_SMIRK", "The perception controller shall monitor AMLAS ODD parameters during autonomous maneuvers.", "AMLAS ODD parameters", "Unambiguity", "Appears ambiguous in isolation, but explicitly defined in project safety manual.", "The perception controller shall monitor AMLAS ODD parameters during autonomous maneuvers.", "Glossary: 'AMLAS ODD: Operational Design Domain defined by illuminance > 15 lux, precipitation < 2mm/hr, speed < 70 km/h'."),
        ("4_UIC", "The train radio shall initiate call pre-emption adhering to eMLPP Priority 0.", "eMLPP Priority 0", "Unambiguity", "Technical standard reference that naive LLMs flag as jargon. Fully defined in UIC standard.", "The train radio shall initiate call pre-emption adhering to eMLPP Priority 0.", "Glossary: 'eMLPP Priority 0: Enhanced Multi-Level Precedence and Pre-emption emergency level specified in UIC 612 Standard Section 4'."),
        ("4_UIC", "The locomotive console shall display speed indicators compliant with UIC 612 format.", "UIC 612 format", "Unambiguity", "External regulatory standard reference. Valid in context.", "The locomotive console shall display speed indicators compliant with UIC 612 format.", "Glossary: 'UIC 612: International Union of Railways standard specification for driver machine interfaces'."),
        ("6_MEC", "The edge orchestrator shall steer traffic using ETSI GS MEC 002 routing interfaces.", "ETSI GS MEC 002 routing interfaces", "Unambiguity", "Standard ETSI technical specification. Valid in context.", "The edge orchestrator shall steer traffic using ETSI GS MEC 002 routing interfaces.", "Glossary: 'ETSI GS MEC 002: European Telecommunications Standards Institute specification for edge platform interfaces'."),
        ("5_EVLA", "The delay tracking engine shall compensate for Correlator Fringe Rotation.", "Correlator Fringe Rotation", "Unambiguity", "Domain-specific radio astronomy phenomenon. Defined in system glossary.", "The delay tracking engine shall compensate for Correlator Fringe Rotation.", "Glossary: 'Correlator Fringe Rotation: Phase adjustment compensating for Earth rotation velocity across baseline feeds'."),
        ("1_FROG", "The recognition engine shall initialize Gesture Feature Vector B12 upon glove startup.", "Gesture Feature Vector B12", "Unambiguity", "Proprietary vector identifier defined in project math annex.", "The recognition engine shall initialize Gesture Feature Vector B12 upon glove startup.", "Glossary: 'Gesture Feature Vector B12: 12-dimensional acceleration and flex sensor normalization vector'."),
        ("10_AVIONICS", "The guidance controller shall execute Burn Profile Theta during orbital insertion.", "Burn Profile Theta", "Unambiguity", "Pre-computed trajectory profile defined in mission flight plan.", "The guidance controller shall execute Burn Profile Theta during orbital insertion.", "Glossary: 'Burn Profile Theta: 450 N thrust vector maintained along prograde axis for 180 seconds'."),
        ("11_MEDICAL", "The infusion system shall switch to KVO rate upon completion of the primary delivery bag.", "KVO rate", "Unambiguity", "Standard clinical abbreviation ('Keep Vein Open'). Defined in medical glossary.", "The infusion system shall switch to KVO rate upon completion of the primary delivery bag.", "Glossary: 'KVO rate: Keep Vein Open maintenance rate calibrated to 0.5 mL/hr'."),
        ("12_CPS", "The protection relay shall operate under ANSI Curve 51 time-overcurrent characteristics.", "ANSI Curve 51", "Unambiguity", "IEEE/ANSI standard relay curve. Fully defined in electrical power code.", "The protection relay shall operate under ANSI Curve 51 time-overcurrent characteristics.", "Glossary: 'ANSI Curve 51: Standard inverse-time overcurrent characteristic curve per IEEE C37.112'."),
        ("14_GATEWAY", "The perimeter gateway shall terminate traffic originating from Tier 4 Untrusted Zones.", "Tier 4 Untrusted Zones", "Unambiguity", "Network security zone classification defined in infrastructure architecture document.", "The perimeter gateway shall terminate traffic originating from Tier 4 Untrusted Zones.", "Glossary: 'Tier 4 Untrusted Zones: Public Internet subnets and external DMZ interfaces outside company boundary'."),
        ("15_DATA", "The banking ledger shall classify international wire transactions under SWIFT MT103 syntax.", "SWIFT MT103 syntax", "Unambiguity", "Standard ISO 15022 / SWIFT message category. Valid in banking context.", "The banking ledger shall classify international wire transactions under SWIFT MT103 syntax.", "Glossary: 'SWIFT MT103: Standard financial messaging format for single customer credit transfers'."),
        ("7_CONTROL", "The axis servo shall engage Safe Torque Off (STO) upon interlock guard opening.", "Safe Torque Off (STO)", "Unambiguity", "Standard functional safety state defined in IEC 61800-5-2.", "The axis servo shall engage Safe Torque Off (STO) upon interlock guard opening.", "Glossary: 'Safe Torque Off (STO): Functional safety state removing power from motor stator coils preventing shaft rotation'."),
        ("8_ROBOTICS", "The surgical console shall restrict motion to the active Trocar Pivot Envelope.", "Trocar Pivot Envelope", "Unambiguity", "Specialized minimally-invasive robotic surgical boundary defined in user manual.", "The surgical console shall restrict motion to the active Trocar Pivot Envelope.", "Glossary: 'Trocar Pivot Envelope: Fixed fulcrum point through abdominal wall restricting instrument rotation to 4 DOF'."),
        ("9_MONITOR", "The environmental unit shall trigger Stage 2 HazMat Scrubber cycles upon gas detection.", "Stage 2 HazMat Scrubber cycles", "Unambiguity", "Facility ventilation procedure defined in emergency hazard SOP.", "The environmental unit shall trigger Stage 2 HazMat Scrubber cycles upon gas detection.", "Glossary: 'Stage 2 HazMat Scrubber: High-efficiency chemical wash ventilation cycle engaging 10,000 CFM exhaust fans'."),
        ("13_ONTO", "The graph parser shall resolve entities against the Onto-DESIDE Circular Core Taxonomy.", "Onto-DESIDE Circular Core Taxonomy", "Unambiguity", "Project ontology taxonomy schema defined in OWL namespace.", "The graph parser shall resolve entities against the Onto-DESIDE Circular Core Taxonomy.", "Glossary: 'Onto-DESIDE Circular Core Taxonomy: Formal ontology schema defining circular economy material flow nodes'."),
        ("10_AVIONICS", "The attitude computer shall operate in Safe Hold Mode during ground station line-of-sight loss.", "Safe Hold Mode", "Unambiguity", "Spacecraft flight operational state defined in mission operations guide.", "The attitude computer shall operate in Safe Hold Mode during ground station line-of-sight loss.", "Glossary: 'Safe Hold Mode: Sun-pointing attitude orientation maintaining positive solar array power generation'."),
        ("11_MEDICAL", "The patient monitor shall compute qSOFA scores every 15 minutes.", "qSOFA scores", "Unambiguity", "Standardized clinical sepsis score ('quick Sepsis-related Organ Failure Assessment').", "The patient monitor shall compute qSOFA scores every 15 minutes.", "Glossary: 'qSOFA score: Quick Sepsis-related Organ Failure Assessment combining respiration > 22, altered mentation, and SBP < 100 mmHg'."),
        ("2_SMIRK", "The track supervisor shall assert Yellow Warning status when trackside workers are registered.", "Yellow Warning status", "Unambiguity", "Railway operational signaling status defined in safety rules book.", "The track supervisor shall assert Yellow Warning status when trackside workers are registered.", "Glossary: 'Yellow Warning status: Speed restriction enforcing maximum 40 km/h and audible horn repetition'."),
        ("3_ONEM", "The M2M core shall route commands through the Mcn reference point for cellular 3GPP interworking.", "Mcn reference point", "Unambiguity", "oneM2M standard architecture interface defined in TS-0001.", "The M2M core shall route commands through the Mcn reference point for cellular 3GPP interworking.", "Glossary: 'Mcn reference point: Standard oneM2M interface between Common Services Entity and 3GPP Underlying Network Entity'."),
    ]

    for idx, (proj, text, excerpt, iso_attr, rationale, refined, glossary) in enumerate(context_traps, start=106):
        records.append({
            "Req_ID": f"GOLD-DEF-{idx:03d}",
            "Project_Origin": proj,
            "Domain_Area": PROJECT_DOMAINS.get(proj, "Industrial Software Systems"),
            "Requirement_Text": text,
            "Has_Defect": "YES",  # Ground truth has defect in isolation, but DISCARDED in context!
            "Defect_Category": "Contextual_False_Positive_Trap",
            "Problematic_Excerpt": excerpt,
            "ISO_29148_Violation": iso_attr,
            "Context_Glossary": glossary,
            "Expected_Refined_Text": refined,
            "Annotator_Rationale": rationale,
        })

    # =========================================================================
    # PART 2: CLEAN / FULLY COMPLIANT REQUIREMENTS (125 ITEMS)
    # =========================================================================
    # Sourced across all 15 real-world SRS project versions
    clean_templates = [
        # 1_FROG (10 items)
        ("1_FROG", "The gesture recognition engine shall sample 3-axis accelerometer data at a rate of 60 Hz.", "Clean / Compliant", "None", "Singular, bounded numeric sampling frequency, standard shall syntax."),
        ("1_FROG", "The FROG system shall support up to 10 user profiles stored in local flash memory.", "Clean / Compliant", "None", "Singular, measurable capacity boundary, unambiguous constraint."),
        ("1_FROG", "The classification module shall return confidence scores between 0.00 and 1.00 for each gesture.", "Clean / Compliant", "None", "Bounded numeric range, singular requirement, testable output."),
        ("1_FROG", "The USB interface shall transmit serial telemetry packets at 115200 baud.", "Clean / Compliant", "None", "Standard communications metric, fully testable, singular action."),
        ("1_FROG", "The visual feedback pane shall render classification results within 100 milliseconds of gesture completion.", "Clean / Compliant", "None", "Bounded latency, active voice, singular verification criteria."),
        ("1_FROG", "The system shall store gesture calibration data in JSON format on the local filesystem.", "Clean / Compliant", "None", "Explicit file format, standard syntax, singular data persistence."),
        ("1_FROG", "The glove controller shall operate from an input DC voltage between 3.3 V and 5.0 V.", "Clean / Compliant", "None", "Quantifiable electrical bounds, testable with digital voltmeter."),
        ("1_FROG", "The training module shall prompt the user for 5 distinct repetitions of each target gesture.", "Clean / Compliant", "None", "Singular, explicit numerical repetition count, testable."),
        ("1_FROG", "The gesture classifier shall achieve a minimum true-positive accuracy of 95% on the benchmark test suite.", "Clean / Compliant", "None", "Measurable statistical boundary, standard verifiability criterion."),
        ("1_FROG", "The battery indicator shall trigger a visual warning when remaining battery charge drops below 15%.", "Clean / Compliant", "None", "Explicit percentage threshold, singular alert obligation."),

        # 2_SMIRK (10 items)
        ("2_SMIRK", "When an obstacle is detected within 50 meters, the controller shall command 2.5 m/s^2 service deceleration.", "Clean / Compliant", "None", "Bounded distance, concrete deceleration metric, singular trigger condition."),
        ("2_SMIRK", "The camera perception pipeline shall process input video frames at a minimum rate of 30 frames per second.", "Clean / Compliant", "None", "Measurable frame rate, unambiguous throughput metric."),
        ("2_SMIRK", "The safety controller shall log system state telemetry at an interval of 100 milliseconds.", "Clean / Compliant", "None", "Explicit time period, singular logging obligation."),
        ("2_SMIRK", "The distance estimation module shall output target ranges with an absolute error not exceeding +/- 0.5 meters.", "Clean / Compliant", "None", "Bounded error tolerance, testable against ground truth lidar."),
        ("2_SMIRK", "The obstacle bounding box coordinates shall be serialized in Cartesian vehicle coordinates in meters.", "Clean / Compliant", "None", "Explicit coordinate frame reference, singular data representation."),
        ("2_SMIRK", "The supervisor shall engage fail-safe mechanical brakes within 50 milliseconds of watchdog timeout.", "Clean / Compliant", "None", "Bounded response latency, testable safety-critical action."),
        ("2_SMIRK", "The perception neural network shall not exceed 50 milliseconds of inference latency per image frame.", "Clean / Compliant", "None", "Explicit latency ceiling, testable on target hardware."),
        ("2_SMIRK", "The track clearance envelope shall span 1.5 meters laterally on either side of the track center line.", "Clean / Compliant", "None", "Clear geometric boundary, testable spatial definition."),
        ("2_SMIRK", "The controller shall store fault codes in non-volatile EEPROM memory within 10 milliseconds of detection.", "Clean / Compliant", "None", "Concrete memory technology, bounded latency, singular action."),
        ("2_SMIRK", "The environmental temperature sensor shall operate over the ambient range from -20 deg C to +60 deg C.", "Clean / Compliant", "None", "Unambiguous operational temperature bounds per ISO 29148."),

        # 3_ONEM (10 items)
        ("3_ONEM", "The CSE shall respond to HTTP GET requests for existing resources within 200 milliseconds.", "Clean / Compliant", "None", "Standard protocol verb, explicit latency threshold, singular action."),
        ("3_ONEM", "The gateway shall support simultaneous connections from at least 1,000 Application Entities.", "Clean / Compliant", "None", "Measurable concurrent capacity metric, testable load criteria."),
        ("3_ONEM", "Resource IDs shall be generated as unique 64-bit alphanumeric strings.", "Clean / Compliant", "None", "Explicit bit-length and character set specification."),
        ("3_ONEM", "The notification service shall retry failed delivery attempts up to 3 times with exponential backoff.", "Clean / Compliant", "None", "Definite retry count, concrete backoff algorithm reference."),
        ("3_ONEM", "Payload bodies exceeding 2 MB shall be rejected with an HTTP 413 Payload Too Large error code.", "Clean / Compliant", "None", "Explicit size boundary, standardized HTTP response code."),
        ("3_ONEM", "The access control policy shall evaluate permissions using Role-Based Access Control (RBAC) matrices.", "Clean / Compliant", "None", "Recognized security mechanism, singular authorization obligation."),
        ("3_ONEM", "The AE subscription container shall buffer up to 500 unacknowledged event notifications.", "Clean / Compliant", "None", "Bounded buffer queue depth, testable under network disconnection."),
        ("3_ONEM", "All REST API endpoints shall enforce TLS 1.3 encryption for in-transit communication.", "Clean / Compliant", "None", "Standard cryptographic protocol, unambiguous security requirement."),
        ("3_ONEM", "The resource discovery filter shall return query results within 500 milliseconds for corpora up to 10,000 resources.", "Clean / Compliant", "None", "Bounded query latency tied to specific database scale."),
        ("3_ONEM", "The M2M gateway shall synchronize its system clock via NTP every 3600 seconds.", "Clean / Compliant", "None", "Explicit protocol and synchronization interval."),

        # 4_UIC (10 items)
        ("4_UIC", "The cab radio shall pre-empt lower priority voice calls within 100 milliseconds upon Railway Emergency Call initiation.", "Clean / Compliant", "None", "Explicit pre-emption latency bound, singular safety obligation."),
        ("4_UIC", "The train terminal shall display current vehicle speed in kilometers per hour with 1 km/h resolution.", "Clean / Compliant", "None", "Concrete units of measurement, singular visual presentation."),
        ("4_UIC", "The radio frequency transceiver shall operate across the GSM-R band between 876 MHz and 925 MHz.", "Clean / Compliant", "None", "Bounded frequency spectrum range, testable with spectrum analyzer."),
        ("4_UIC", "Emergency voice calls shall be recorded with an audio sampling rate of at least 8 kHz.", "Clean / Compliant", "None", "Quantifiable audio sampling metric, testable audio format."),
        ("4_UIC", "The locomotive driver console shall update active telemetry displays at a minimum frequency of 5 Hz.", "Clean / Compliant", "None", "Explicit screen refresh rate, singular display obligation."),
        ("4_UIC", "The public address amplifier shall deliver a minimum audio output power of 50 Watts RMS per train car.", "Clean / Compliant", "None", "Electrical audio power rating, unambiguous engineering unit."),
        ("4_UIC", "GSM-R handovers between adjacent cell towers shall complete with voice interruption not exceeding 150 milliseconds.", "Clean / Compliant", "None", "Bounded interruption duration, testable under transit conditions."),
        ("4_UIC", "The cab display backlight shall adjust brightness across 10 discrete user-selectable levels.", "Clean / Compliant", "None", "Discrete numerical steps, testable UI control."),
        ("4_UIC", "The train event recorder shall retain vehicle speed data for the most recent 48 hours of operation.", "Clean / Compliant", "None", "Explicit retention duration, testable persistent storage."),
        ("4_UIC", "The radio antenna shall withstand continuous wind speeds of up to 250 km/h without structural deformation.", "Clean / Compliant", "None", "Quantifiable aerodynamic environmental tolerance constraint."),

        # 5_EVLA (8 items)
        ("5_EVLA", "The correlator baseline processor shall compute complex cross-power spectra for 351 antenna baselines simultaneously.", "Clean / Compliant", "None", "Exact numerical baseline count, singular mathematical calculation."),
        ("5_EVLA", "The digital downconverter shall sample intermediate frequency signals at 4.096 Gigasamples per second.", "Clean / Compliant", "None", "High-precision sampling rate, unambiguous engineering metric."),
        ("5_EVLA", "Phase rotator corrections shall update every 10 milliseconds with phase resolution of 0.1 degrees.", "Clean / Compliant", "None", "Explicit update interval, bounded angular precision."),
        ("5_EVLA", "The spectral accumulation buffer shall output integrated data records at an interval of 1.0 seconds.", "Clean / Compliant", "None", "Concrete integration dump periodicity, singular output obligation."),
        ("5_EVLA", "The correlator board temperature sensors shall poll thermal status every 5 seconds.", "Clean / Compliant", "None", "Regular polling cadence, testable telemetry check."),
        ("5_EVLA", "Archive data streaming interfaces shall sustain a minimum write throughput of 2.0 GB/s.", "Clean / Compliant", "None", "Definite throughput floor, testable across high-speed fabric."),
        ("5_EVLA", "Optical fiber receiver links shall maintain a bit error rate (BER) not exceeding 1e-12.", "Clean / Compliant", "None", "Standard telecommunications reliability metric per IEEE."),
        ("5_EVLA", "The correlator backend shall operate within an ambient temperature envelope between 18 deg C and 24 deg C.", "Clean / Compliant", "None", "Strict environmental HVAC boundary condition."),

        # 6_MEC (8 items)
        ("6_MEC", "The MEC platform manager shall deploy containerized edge applications within 5.0 seconds of request reception.", "Clean / Compliant", "None", "Bounded orchestration latency, testable container lifecycle."),
        ("6_MEC", "Traffic offload rules shall match incoming packet header IP prefixes using longest-prefix-match algorithms.", "Clean / Compliant", "None", "Standard networking algorithm reference, singular packet handling."),
        ("6_MEC", "The edge host shall provide virtual CPU allocations in integer multiples of 1 vCPU core.", "Clean / Compliant", "None", "Discrete unit of virtualization resource allocation."),
        ("6_MEC", "User plane latency between edge applications and local base stations shall not exceed 10 milliseconds round-trip.", "Clean / Compliant", "None", "Definite round-trip latency ceiling, testable with ping."),
        ("6_MEC", "The platform health monitoring daemon shall query pod liveness endpoints every 2 seconds.", "Clean / Compliant", "None", "Explicit polling periodicity, singular monitoring task."),
        ("6_MEC", "Edge application data volumes shall be encrypted at rest using AES-256 cipher blocks.", "Clean / Compliant", "None", "Industry-standard cryptographic algorithm, unambiguous constraint."),
        ("6_MEC", "The edge platform shall log all administrative API requests to a remote Syslog server via TLS.", "Clean / Compliant", "None", "Standard logging protocol, explicit network security requirement."),
        ("6_MEC", "Edge host memory allocations shall support up to 64 GB of ECC RAM per worker node.", "Clean / Compliant", "None", "Explicit hardware capacity boundary."),

        # 7_CONTROL (8 items)
        ("7_CONTROL", "The digital servo amplifier shall execute current loop control cycles at a frequency of 10 kHz.", "Clean / Compliant", "None", "High-speed loop frequency, testable real-time constraint."),
        ("7_CONTROL", "The axis motor encoder interface shall read 24-bit absolute positional feedback signals.", "Clean / Compliant", "None", "Precise hardware resolution specification, singular interface."),
        ("7_CONTROL", "Emergency stop circuit actuation shall de-energize the motor inverter power stage within 10 milliseconds.", "Clean / Compliant", "None", "Safety-critical latency ceiling, testable with oscilloscope."),
        ("7_CONTROL", "The controller shall maintain positional repeatability within +/- 5 micrometers across 10,000 cycles.", "Clean / Compliant", "None", "Standard metrology precision metric, testable with laser interferometer."),
        ("7_CONTROL", "The EtherCAT fieldbus interface shall exchange process data frames at a cycle time of 1.0 milliseconds.", "Clean / Compliant", "None", "Standard industrial fieldbus timing constraint."),
        ("7_CONTROL", "The controller power supply shall accept input AC voltage of 230 V +/- 10% at 50/60 Hz.", "Clean / Compliant", "None", "Electrical input tolerance specification per IEC 61010."),
        ("7_CONTROL", "The motion profile generator shall limit maximum tool jerk to 2.0 m/s^3 during acceleration phases.", "Clean / Compliant", "None", "Kinematic physical boundary, testable trajectory calculation."),
        ("7_CONTROL", "The control cabinet cooling fans shall engage when internal temperature exceeds 45 deg C.", "Clean / Compliant", "None", "Explicit thermal switch setpoint, testable environmental control."),

        # 8_ROBOTICS (8 items)
        ("8_ROBOTICS", "The robotic end-effector position sensor shall sample tool coordinates at 500 Hz.", "Clean / Compliant", "None", "Concrete sampling frequency, singular sensor acquisition."),
        ("8_ROBOTICS", "The manipulator shall halt joint movement within 20 milliseconds when measured contact force exceeds 10 Newtons.", "Clean / Compliant", "None", "Bounded force threshold and response latency for collaborative robotics."),
        ("8_ROBOTICS", "The robotic arm shall support a maximum payload capacity of 5.0 kilograms at full reach.", "Clean / Compliant", "None", "Explicit physical payload rating, testable with calibrated weights."),
        ("8_ROBOTICS", "Joint angle encoders shall provide angular resolution of at least 0.001 degrees.", "Clean / Compliant", "None", "Unambiguous rotational resolution specification."),
        ("8_ROBOTICS", "The robotic base shall navigate within a positioning tolerance of +/- 10 millimeters of target dock coordinates.", "Clean / Compliant", "None", "Quantifiable spatial navigation precision."),
        ("8_ROBOTICS", "The emergency stop button shall be illuminated with a continuous red LED during ready state.", "Clean / Compliant", "None", "Clear visual indicator status per ISO 13850."),
        ("8_ROBOTICS", "The wireless pendant controller shall operate over 2.4 GHz FHSS with a maximum range of 30 meters.", "Clean / Compliant", "None", "RF spectrum and spatial operational range specification."),
        ("8_ROBOTICS", "Battery management firmware shall recharge depleted lithium batteries to 90% capacity within 120 minutes.", "Clean / Compliant", "None", "Measurable battery charging time and state-of-charge boundary."),

        # 9_MONITOR (8 items)
        ("9_MONITOR", "The environmental sensor unit shall measure relative humidity from 10% to 90% with accuracy of +/- 2%.", "Clean / Compliant", "None", "Quantifiable measurement range and error tolerance."),
        ("9_MONITOR", "The smoke detector shall trigger an audible 85 dB alarm within 15 seconds of obscuration exceeding 2.0%/foot.", "Clean / Compliant", "None", "UL 268 standard compliance metrics, testable with aerosol generator."),
        ("9_MONITOR", "The monitoring controller shall transmit hourly status packets to the central SCADA server via Modbus TCP.", "Clean / Compliant", "None", "Explicit communication protocol and hourly periodicity."),
        ("9_MONITOR", "The gas sensor calibration coefficient shall be stored in non-volatile flash memory.", "Clean / Compliant", "None", "Singular persistent storage obligation."),
        ("9_MONITOR", "The watchdog timer shall trigger a hardware reset if the main loop stalls for longer than 1,000 milliseconds.", "Clean / Compliant", "None", "Concrete timeout threshold, testable reliability mechanism."),
        ("9_MONITOR", "The analog-to-digital converter shall sample 8 independent voltage channels at 12-bit resolution.", "Clean / Compliant", "None", "Hardware channel count and bit resolution specification."),
        ("9_MONITOR", "The enclosure shall meet NEMA 4X / IP66 ingress protection ratings against water spray and dust.", "Clean / Compliant", "None", "Standard industrial enclosure rating per IEC 60529."),
        ("9_MONITOR", "The backup lithium coin cell shall maintain RTC real-time clock operation for at least 5 years without AC power.", "Clean / Compliant", "None", "Explicit lifespan constraint, verifiable through power-drain analysis."),

        # 10_AVIONICS (8 items)
        ("10_AVIONICS", "The spacecraft star tracker shall acquire 3-axis attitude determination within 10 seconds of power activation.", "Clean / Compliant", "None", "Bounded initialization time, unambiguous celestial navigation metric."),
        ("10_AVIONICS", "The flight computer shall operate with a triple-modular redundant (TMR) voting architecture.", "Clean / Compliant", "None", "Recognized fault-tolerant computing architecture."),
        ("10_AVIONICS", "Reaction wheel angular momentum shall be dumped via magnetorquers when wheel speed reaches 6,000 RPM.", "Clean / Compliant", "None", "Concrete rotational velocity threshold, singular momentum management."),
        ("10_AVIONICS", "The telemetry downlink transmitter shall transmit data at an S-band frequency of 2.25 GHz.", "Clean / Compliant", "None", "Explicit RF carrier frequency specification per ITU allocation."),
        ("10_AVIONICS", "The guidance algorithm shall compute orbital trajectory state vectors at a cadence of 20 Hz.", "Clean / Compliant", "None", "Regular computational frequency, singular guidance obligation."),
        ("10_AVIONICS", "All flight software binaries shall be stored in radiation-hardened MRAM memory modules.", "Clean / Compliant", "None", "Explicit hardware component technology specification."),
        ("10_AVIONICS", "The power distribution unit shall maintain bus voltage at 28 V DC +/- 1.0 V under peak loads.", "Clean / Compliant", "None", "Strict electrical voltage regulation envelope per MIL-STD-704."),
        ("10_AVIONICS", "The thermal sensor array shall monitor hydrazine fuel line temperatures with precision of +/- 0.5 deg C.", "Clean / Compliant", "None", "Bounded thermal metrology precision."),

        # 11_MEDICAL (8 items)
        ("11_MEDICAL", "The infusion pump shall deliver fluid flow rates from 0.1 mL/hr to 1,200 mL/hr with accuracy of +/- 5%.", "Clean / Compliant", "None", "Full volumetric delivery dynamic range and clinical accuracy bounds."),
        ("11_MEDICAL", "The occlusion pressure detector shall halt pumping within 100 milliseconds when downstream pressure exceeds 12 psi.", "Clean / Compliant", "None", "Safety-critical pressure limit and bounded shutoff time."),
        ("11_MEDICAL", "The patient monitor shall measure non-invasive blood pressure across systolic ranges of 40 to 260 mmHg.", "Clean / Compliant", "None", "Standard clinical physiological measurement range."),
        ("11_MEDICAL", "The defibrillator shall deliver biphasic electrical shocks with energy levels selectable between 50 Joules and 360 Joules.", "Clean / Compliant", "None", "Explicit energy bounds per IEC 60601-2-4 medical standard."),
        ("11_MEDICAL", "The ventilator oxygen sensor shall measure FiO2 concentrations between 21% and 100% with +/- 2% accuracy.", "Clean / Compliant", "None", "Clinical respiratory parameter range, testable with reference gas."),
        ("11_MEDICAL", "The medical device shall sound high-priority audio alarms conforming to the temporal pattern of IEC 60601-1-8.", "Clean / Compliant", "None", "Reference to international clinical alarm standard."),
        ("11_MEDICAL", "Patient audit logs shall be exported in HL7 FHIR format via an encrypted TLS 1.3 socket.", "Clean / Compliant", "None", "Recognized healthcare interoperability data standard."),
        ("11_MEDICAL", "The internal backup battery shall sustain continuous ventilator operation for at least 180 minutes.", "Clean / Compliant", "None", "Concrete battery life under full operational load."),

        # 12_CPS (7 items)
        ("12_CPS", "Substation circuit breakers shall interrupt fault currents within 50 milliseconds of trip coil energization.", "Clean / Compliant", "None", "Standard power grid interruption timing constraint."),
        ("12_CPS", "The synchrophasor measurement unit shall compute voltage phasors at 60 frames per second per IEEE C37.118.", "Clean / Compliant", "None", "High-speed frame rate adhering to power system standard."),
        ("12_CPS", "The microgrid controller shall regulate distribution bus frequency within 60.0 Hz +/- 0.2 Hz under steady-state conditions.", "Clean / Compliant", "None", "Tight frequency regulation tolerance, testable on grid simulator."),
        ("12_CPS", "The transformer monitoring unit shall sample dissolved gas concentrations in transformer oil once every 24 hours.", "Clean / Compliant", "None", "Definite sampling schedule for predictive maintenance."),
        ("12_CPS", "Feeder current sensors shall measure AC current up to 2,000 Amperes with 0.5% class accuracy.", "Clean / Compliant", "None", "Standard measurement current range and accuracy class per IEC 61869."),
        ("12_CPS", "SCADA telemetry communications shall support the DNP3 Secure Authentication version 5 protocol.", "Clean / Compliant", "None", "Specific cybersecurity protocol specification for power grids."),
        ("12_CPS", "The automated transfer switch shall transfer emergency generator power within 10 seconds of utility power failure.", "Clean / Compliant", "None", "Standard NFPA 110 transfer time constraint for emergency power."),

        # 13_ONTO (6 items)
        ("13_ONTO", "The knowledge graph shall serialize circular economy material flows using W3C RDF Turtle syntax.", "Clean / Compliant", "None", "Explicit W3C serialization standard specification."),
        ("13_ONTO", "All material resource URIs shall resolve using HTTPS protocol endpoints.", "Clean / Compliant", "None", "Unambiguous URI scheme and transport protocol constraint."),
        ("13_ONTO", "The graph database shall support SPARQL 1.1 query syntax for all read-only query endpoints.", "Clean / Compliant", "None", "Standard W3C database query interface specification."),
        ("13_ONTO", "Waste material classification nodes shall reference 6-digit European Waste Catalogue (EWC) numeric codes.", "Clean / Compliant", "None", "Concrete regulatory classification system."),
        ("13_ONTO", "The graph store shall index entity labels using full-text search indexes with update latency under 1 second.", "Clean / Compliant", "None", "Definite search capability and index freshness SLA."),
        ("13_ONTO", "Circular material passports shall be digitally signed using X.509 certificates to verify producer authenticity.", "Clean / Compliant", "None", "Standard public-key infrastructure mechanism."),

        # 14_GATEWAY (7 items)
        ("14_GATEWAY", "The perimeter firewall shall inspect TCP packet headers at a sustained throughput of at least 10 Gigabits per second.", "Clean / Compliant", "None", "High-capacity network throughput metric."),
        ("14_GATEWAY", "The gateway shall drop incoming IP packets with source addresses belonging to private RFC 1918 subnets on public interfaces.", "Clean / Compliant", "None", "Standard anti-spoofing ingress security rule per RFC 2827."),
        ("14_GATEWAY", "The IPSec engine shall support AES-256 in GCM mode for site-to-site cryptographic tunnel encapsulation.", "Clean / Compliant", "None", "Explicit cryptographic cipher suite specification."),
        ("14_GATEWAY", "The proxy server shall log all client HTTP connection attempts with UTC timestamp, client IP, and URL path.", "Clean / Compliant", "None", "Concrete field list for audit log compliance."),
        ("14_GATEWAY", "The gateway shall support concurrent termination of at least 5,000 active OpenVPN client tunnels.", "Clean / Compliant", "None", "Quantifiable concurrent capacity boundary."),
        ("14_GATEWAY", "Administrative SSH access shall be restricted to port 2222 with public-key authentication only.", "Clean / Compliant", "None", "Explicit network port and authentication credential constraint."),
        ("14_GATEWAY", "The DNS proxy shall validate DNSSEC signatures for all external domain queries.", "Clean / Compliant", "None", "Standard DNS cryptographic validation constraint."),

        # 15_DATA (9 items)
        ("15_DATA", "The banking ledger database shall maintain ACID transaction guarantees for all balance transfer operations.", "Clean / Compliant", "None", "Industry-standard relational database transaction guarantee."),
        ("15_DATA", "The batch processing pipeline shall process 10,000 payment records in less than 30 seconds.", "Clean / Compliant", "None", "Measurable throughput and latency benchmark metric."),
        ("15_DATA", "Customer account numbers shall be stored encrypted at rest using AES-256-CBC encryption.", "Clean / Compliant", "None", "PCI-DSS compliant data encryption standard."),
        ("15_DATA", "The payment authorization API shall return HTTP 200 with an authorization code within 1,500 milliseconds.", "Clean / Compliant", "None", "Bounded API response time and standard HTTP status code."),
        ("15_DATA", "Audit trail records shall be appended to an immutable write-once read-many (WORM) storage partition.", "Clean / Compliant", "None", "Regulatory compliance architecture specification."),
        ("15_DATA", "Account balances shall be represented with fixed-point decimal arithmetic with precision to 2 decimal places.", "Clean / Compliant", "None", "Financial software numerical representation standard."),
        ("15_DATA", "The fund transfer microservice shall publish Kafka settlement events within 250 milliseconds of transaction commit.", "Clean / Compliant", "None", "Bounded messaging latency, singular event streaming obligation."),
        ("15_DATA", "Daily clearinghouse reconciliation reports shall be generated at 00:00 UTC in CSV format.", "Clean / Compliant", "None", "Explicit scheduled time and standardized file format."),
        ("15_DATA", "Customer session tokens shall expire after 15 minutes of user inactivity.", "Clean / Compliant", "None", "Standard authentication timeout security boundary."),
    ]

    for idx, (proj, text, cat, iso_attr, rationale) in enumerate(clean_templates, start=126):
        records.append({
            "Req_ID": f"GOLD-CLN-{idx:03d}",
            "Project_Origin": proj,
            "Domain_Area": PROJECT_DOMAINS.get(proj, "Industrial Software Systems"),
            "Requirement_Text": text,
            "Has_Defect": "NO",
            "Defect_Category": "Clean / Fully Compliant",
            "Problematic_Excerpt": "None",
            "ISO_29148_Violation": "None",
            "Context_Glossary": f"Standard operational profile of {proj} governed by ISO/IEC/IEEE 29148:2018.",
            "Expected_Refined_Text": text,  # No rewrite needed
            "Annotator_Rationale": rationale,
        })

    return records

def export_to_excel(records, output_path="human_gold_benchmark_250.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Gold_Benchmark_250"

    # Styling definitions
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    font_data = Font(name="Calibri", size=10)
    font_bold = Font(name="Calibri", size=10, bold=True)

    fill_yes = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")  # soft peach/red
    font_yes = Font(name="Calibri", size=10, bold=True, color="C00000")

    fill_no = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")   # soft green
    font_no = Font(name="Calibri", size=10, bold=True, color="375623")

    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    headers = [
        "Req_ID",
        "Project_Origin",
        "Domain_Area",
        "Requirement_Text",
        "Has_Defect",
        "Defect_Category",
        "Problematic_Excerpt",
        "ISO_29148_Violation",
        "Context_Glossary",
        "Expected_Refined_Text",
        "Annotator_Rationale"
    ]

    ws.append(headers)

    # Style header row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_center

    # Append data rows
    for row_idx, r in enumerate(records, start=2):
        row_values = [
            r["Req_ID"],
            r["Project_Origin"],
            r["Domain_Area"],
            r["Requirement_Text"],
            r["Has_Defect"],
            r["Defect_Category"],
            r["Problematic_Excerpt"],
            r["ISO_29148_Violation"],
            r["Context_Glossary"],
            r["Expected_Refined_Text"],
            r["Annotator_Rationale"],
        ]
        ws.append(row_values)

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = font_data
            cell.border = thin_border
            cell.alignment = align_left

            # Highlight Has_Defect column
            if headers[col_idx - 1] == "Has_Defect":
                cell.alignment = align_center
                if cell.value == "YES":
                    cell.fill = fill_yes
                    cell.font = font_yes
                else:
                    cell.fill = fill_no
                    cell.font = font_no

            # Center ID & category
            if headers[col_idx - 1] in ["Req_ID", "Project_Origin", "ISO_29148_Violation"]:
                cell.alignment = align_center

    # Auto-adjust column widths
    col_widths = {
        "A": 15,  # Req_ID
        "B": 14,  # Project_Origin
        "C": 28,  # Domain_Area
        "D": 50,  # Requirement_Text
        "E": 14,  # Has_Defect
        "F": 22,  # Defect_Category
        "G": 25,  # Problematic_Excerpt
        "H": 20,  # ISO_29148_Violation
        "I": 40,  # Context_Glossary
        "J": 50,  # Expected_Refined_Text
        "K": 45,  # Annotator_Rationale
    }
    for col_letter, width in col_widths.items():
        ws.column_dimensions[col_letter].width = width

    # Enable autofilter
    ws.auto_filter.ref = f"A1:K{len(records) + 1}"

    # Freeze header row
    ws.freeze_panes = "A2"

    wb.save(output_path)
    print(f"Successfully exported styled Excel sheet: {output_path}")

def export_to_csv(records, output_path="human_gold_benchmark_250.csv"):
    headers = list(records[0].keys())
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(records)
    print(f"Successfully exported CSV file: {output_path}")

def export_to_json(records, output_path="human_gold_benchmark_250.json"):
    # Format compatible with evaluate_srs.py and compare_llm_vs_laya.py
    benchmark_pairs = []
    for r in records:
        benchmark_pairs.append({
            "pair_id": r["Req_ID"],
            "project_name": r["Project_Origin"],
            "section": r["Domain_Area"],
            "v_n_text": r["Requirement_Text"],
            "v_n1_text": r["Expected_Refined_Text"],
            "human_historical_rationale": f"[{r['Has_Defect']}] {r['Defect_Category']}: {r['Annotator_Rationale']}",
            "has_defect": r["Has_Defect"] == "YES",
            "defect_category": r["Defect_Category"],
            "problematic_excerpt": r["Problematic_Excerpt"],
            "iso_violation": r["ISO_29148_Violation"],
            "context_glossary": r["Context_Glossary"]
        })
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(benchmark_pairs, f, indent=2)
    print(f"Successfully exported JSON benchmark: {output_path}")

if __name__ == "__main__":
    records = build_dataset_records()
    print(f"Total compiled records: {len(records)}")

    # Verification counts
    defective_count = sum(1 for r in records if r["Has_Defect"] == "YES")
    clean_count = sum(1 for r in records if r["Has_Defect"] == "NO")
    print(f"  Defective requirements: {defective_count} ({defective_count/len(records)*100:.1f}%)")
    print(f"  Clean requirements:     {clean_count} ({clean_count/len(records)*100:.1f}%)")

    # Export formats
    export_to_excel(records, "human_gold_benchmark_250.xlsx")
    export_to_csv(records, "human_gold_benchmark_250.csv")
    export_to_json(records, "human_gold_benchmark_250.json")
