# Scientific, Modeling, and Academic Limitations

This document records the boundaries and limitations of the Phase 4 experimental evidence so that all claims in the final ACM paper remain strictly defensible.

---

## 1. Academic / Curriculum Status
1. **Course Context & Textbook Reference:**
   The course project guidelines reference Chapter 14 (Section 14.3.7) of Gordon & Guilfoos (2017), *Introduction to Modeling and Simulation with MATLAB and Python*. Following consultation with the course professor regarding project scope and model selection, the team proceeded with the single-lane **Nagel–Schreckenberg cellular automaton** and its two-class heterogeneous extension. Because the textbook chapter text is not archived in this repository, no line-by-line textbook parity claim or specific formal approval wording is recorded here.
2. **No Empirical Real-World Validation:**
   All automated tests and Experiment D establish **computational verification** (faithfulness of the implementation to the discrete NaSch equations and analytical limits), **not empirical validation**. No loop-detector, trajectory (e.g., NGSIM), or field highway dataset was analyzed; therefore, quantitative real-world flow predictions (e.g., `veh/h` capacity figures) should be interpreted strictly as idealized model outputs under the standard 7.5 m / 1 s scaling.

---

## 2. Structural Model Simplifications
1. **Single-Lane Geometry Without Overtaking:**
   Assumption (A1) forbids lane changing and passing. As Experiment C demonstrates, this makes low-density flow extremely sensitive to even 10% slow vehicles (a $-42.3\%$ drop at $\rho = 0.0667$). Multi-lane highways allow faster vehicles to pass slow trucks, producing a substantially milder capacity penalty than a single-lane ring.
2. **Uniform Vehicle Length and Identical Randomization Parameter $p$:**
   Fast and slow vehicle classes share the same single-cell footprint ($7.5\text{ m}$), identical $+1\text{ cell/step}^2$ acceleration, instantaneous collision-free braking, and identical random slowdown probability $p$. Real heavy trucks occupy 2–3 passenger-car equivalents and have lower acceleration rates and distinct braking dynamics.
3. **Coarse Space–Time Discretization:**
   Discrete $7.5\text{ m}$ cells and $1\text{ s}$ updates approximate continuous headway maintenance, variable driver reaction times, and gradual deceleration coarsely. In particular, instantaneous braking from $v_{\max} = 5$ ($135\text{ km/h}$) to $0$ in a single $1\text{ s}$ step is physically idealized.
4. **Closed Periodic Ring Without Boundary Inflows/Outflows:**
   Periodic boundaries strictly conserve total vehicle count $N$ and class composition $(N_{\text{fast}}, N_{\text{slow}})$ and omit on-ramps, off-ramps, bottlenecks, traffic signals, road curvature, and grade changes.
5. **No Metastability / Slow-to-Start Effect:**
   Standard NaSch uses a single slowdown probability $p$ regardless of whether a vehicle is moving or stopped. Unlike Velocity-Dependent Randomization (VDR) extensions, standard NaSch does not reproduce the empirical two-capacity ("hysteresis / capacity drop") metastability observed on some freeways.

---

## 3. Experimental and Statistical Limitations
1. **Finite-Size Effects in Small Rings:**
   Experiment F shows that short rings ($L \le 100$) exhibit a $+1.0\%$ to $+2.1\%$ positive flow bias relative to $L = 1000$. While our $L = 300$ baseline matches $L = 1000$ within `0.19%`, very sharp thermodynamic-limit critical exponents cannot be extracted from $L = 300$ alone.
2. **Finite Warm-Up and Critical Slowing Down:**
   Experiment E confirms convergence by $T_{\text{warm}} = 600$ at $\rho = 0.20, p = 0.30$ and uses $T_{\text{warm}} = 1000$ for heterogeneous platooning, but relaxation times increase near critical transitions, for very large $L$, or when $v_{\max,\text{fast}} - v_{\max,\text{slow}} = 1$. Arbitrary simulation durations never guarantee convergence automatically and should always be checked when parameters change substantially.
3. **Cold-Start Non-Ergodicity at $p = 1.0$:**
   Experiment B initializes vehicles at $v_0 = 0$, causing complete freeze ($J = 0$) at $p = 1.0$. Because $p = 1.0$ is non-ergodic in NaSch, initial speeds $v_0 > 0$ can yield nonzero constant speeds for unobstructed vehicles.
4. **Discrete Density Grid Resolution for Peak Capacity:**
   In Experiment A, observed peak densities ($\rho = 0.1600, 0.1400, 0.1200, 0.1000$ for $p = 0.1 \dots 0.4$) are constrained to our 21-point density grid ($\Delta \rho = 0.02$ near criticality); true continuous peak densities lie within $\pm 0.01$ of the reported grid maxima.
