* 0.9-V Fully Differential Two-Stage OTA with Split-Load CMFB
* Design for CL = 350 fF (Gain-of-4 Switched-Capacitor Stage, 28-nm CMOS)
*
* Subcircuit: OTA_2STAGE
* Pins: vip vin vop von vdd vss
* Parameters:
*   CC_val  = Miller compensation capacitance (default 250 fF)
*   RZ_val  = Nulling resistor (default 1.4 kOhm)
*   M_M11   = Multiplier for second-stage current source M11 (default 18 -> ~90 uA/side)
*   M_M9    = Multiplier for second-stage PMOS M9 (default 7)

.subckt OTA_2STAGE vip vin vop von vdd vss
+ CC_val=260f RZ_val=1.4k M_M11=18 M_M9=7

* ============================================================================
* 1. MAIN AMPLIFIER — FIRST STAGE (Cascoded NMOS Input + Split PMOS Load)
* ============================================================================
* Tail current source M0 (3u/0.3u x 20 -> ~96 uA)
M0 tail vbn vss vss nch w=3u l=0.3u m=20

* Differential input pair M1P, M1N (ULVT NMOS, 2.5u/0.25u x 6)
M1P d1p vip tail vss nch_ulvt w=2.5u l=0.25u m=6
M1N d1n vin tail vss nch_ulvt w=2.5u l=0.25u m=6

* NMOS cascode M3P, M3N (2.5u/0.15u x 3)
M3P xp vbnc d1p vss nch w=2.5u l=0.15u m=3
M3N xn vbnc d1n vss nch w=2.5u l=0.15u m=3

* Fixed PMOS load M5AP, M5AN (1.75u/0.6u x 2, ~4/5 of first-stage current)
M5AP xp vbp vdd vdd pch w=1.75u l=0.6u m=2
M5AN xn vbp vdd vdd pch w=1.75u l=0.6u m=2

* CMFB-controlled PMOS load M5BP, M5BN (0.96u/0.3u x 1, ~1/5 of first-stage current)
M5BP xp vcmc vdd vdd pch w=0.96u l=0.3u m=1
M5BN xn vcmc vdd vdd pch w=0.96u l=0.3u m=1

* ============================================================================
* 2. MAIN AMPLIFIER — SECOND STAGE (ULVT PMOS Common-Source + Miller Comp.)
* ============================================================================
* Second-stage PMOS drivers M9P, M9N (ULVT PMOS, 2u/0.15u x M_M9)
M9P vop xp vdd vdd pch_ulvt w=2u l=0.15u m={M_M9}
M9N von xn vdd vdd pch_ulvt w=2u l=0.15u m={M_M9}

* Second-stage NMOS current sources M11P, M11N (3u/0.3u x M_M11)
M11P vop vbn vss vss nch w=3u l=0.3u m={M_M11}
M11N von vbn vss vss nch w=3u l=0.3u m={M_M11}

* Miller Compensation with Left-Half-Plane Zero (RZ + CC)
RZP xp nzp {RZ_val}
CCP nzp vop {CC_val}

RZN xn nzn {RZ_val}
CCN nzn von {CC_val}

* ============================================================================
* 3. BIAS NETWORK (Single 10-uA Ideal Reference + Tail-Referred Cascode Bias)
* ============================================================================
IREF vdd vbn_ref 10u
MB0 vbn vbn_ref vss vss nch w=3u l=0.3u m=2
V_sense_bn vbn_ref vbn 0

* Mirror 10 uA to PMOS bias diode MBP0 (0.95u/0.6u -> M5A 1.75u/0.6u x2 mirrors ~36.8 uA)
MBN vbp_n vbn vss vss nch w=3u l=0.3u m=2
MBP0 vbp_n vbp_n vdd vdd pch w=0.95u l=0.6u m=1
V_sense_bp vbp_n vbp 0

* Tail-referred cascode bias (IQ ~ 5 uA returns to ground through M0)
* MBQ0 (x8) diode-connected with 10uA mirror -> MBQ1 (x4) sources ~5 uA into MB3 + RBN
MBNQ v_bq vbn vss vss nch w=3u l=0.3u m=2
MBQ0 v_bq v_bq vdd vdd pch_ulvt w=2.5u l=0.2u m=8
MBQ1 vbnc v_bq vdd vdd pch_ulvt w=2.5u l=0.2u m=4
MB3 vbnc vbnc n_rbn vss nch w=1.2u l=0.15u m=1
RBN n_rbn tail 30k

* ============================================================================
* 4. SPLIT-LOAD CMFB (Resistive Sense + VDD Level Shift + Error Amp)
* ============================================================================
* Output CM sense network (500 kOhm || 80 fF)
RS1 vop vcms 500k
CS1 vop vcms 80f
RS2 von vcms 500k
CS2 von vcms 80f

* Level-shift resistor to VDD (1 MOhm)
RUP vdd vcms 1000k

* Reference voltage divider (sets VREF_CM ~ 0.555 V at VDD = 0.9 V)
RD1 vdd vref_cm 575k
RD2 vref_cm vss 925k

* CMFB error amplifier (single-ended NMOS diff pair, ~19 uA tail)
MCT vtail_cm vbn vss vss nch w=3u l=0.3u m=4
MCB n_mclb vref_cm vtail_cm vss nch w=2u l=0.25u m=3
MCA vcmc vcms vtail_cm vss nch w=2u l=0.25u m=3

MCLB n_mclb n_mclb vdd vdd pch w=0.91u l=0.3u m=1
MCLA vcmc vcmc vdd vdd pch w=0.91u l=0.3u m=1

.ends OTA_2STAGE
