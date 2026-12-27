# Engine theory

Every equation the engine uses, and the function that computes it. Equations follow I. M. Daniel and O. Ishai, *Engineering Mechanics of Composite Materials*, 2nd edition (Oxford University Press, 2006). The engine works in SI units throughout.

## Conventions

- Axis 1 is the fiber direction and axis 2 is transverse, in the ply's plane.
- Shear strain is engineering shear: $`\gamma_{12} = 2\varepsilon_{12}`$.
- The ply angle $`\theta`$ is positive counterclockwise from the laminate x axis to fiber axis 1.
- Plies are listed from the bottom face up; $`z`$ is measured from the mid-plane, positive upward.
- Compressive strengths are positive magnitudes.

Input models reject unknown field names. Direct stress, strain and curvature vectors must contain exactly three finite components. Zero stress is valid; NaN and infinity are not measurements and are rejected before calculation. A strength ratio of positive infinity remains valid for an unstressed ply, while a factor of safety must be finite and at least one.

## 1. Ply stiffness (`lamina.py`)

Reciprocity, computed by `Lamina.nu21`:

```math
\nu_{21} = \nu_{12}\,\frac{E_2}{E_1}
```

<!-- code: Lamina.nu21 -->

Positive strain energy requires the following, checked by `Lamina._positive_compliance`, which rejects inputs that break it:

```math
1 - \nu_{12}\nu_{21} > 0 \quad\Longleftrightarrow\quad \nu_{12}^2 < \frac{E_1}{E_2}
```

<!-- code: Lamina._positive_compliance -->

Plane-stress reduced stiffness (Eq. 4.56), computed by `reduced_stiffness`:

```math
\begin{bmatrix}\sigma_1\\ \sigma_2\\ \tau_{12}\end{bmatrix} = \mathbf{Q}\begin{bmatrix}\varepsilon_1\\ \varepsilon_2\\ \gamma_{12}\end{bmatrix},
\qquad
\mathbf{Q} = \begin{bmatrix}
\dfrac{E_1}{1-\nu_{12}\nu_{21}} & \dfrac{\nu_{12}E_2}{1-\nu_{12}\nu_{21}} & 0\\[12pt]
\dfrac{\nu_{12}E_2}{1-\nu_{12}\nu_{21}} & \dfrac{E_2}{1-\nu_{12}\nu_{21}} & 0\\[12pt]
0 & 0 & G_{12}
\end{bmatrix}
```

$`Q_{66} = G_{12}`$ because shear is engineering shear. $`Q_{16} = Q_{26} = 0`$ because, in fiber axes, stretching produces no shear.

<!-- code: reduced_stiffness -->

Plane-stress compliance, the inverse of $`\mathbf{Q}`$, written directly from the engineering constants and computed by `reduced_compliance`:

```math
\begin{bmatrix}\varepsilon_1\\ \varepsilon_2\\ \gamma_{12}\end{bmatrix} = \mathbf{S}\begin{bmatrix}\sigma_1\\ \sigma_2\\ \tau_{12}\end{bmatrix},
\qquad
\mathbf{S} = \begin{bmatrix}
\dfrac{1}{E_1} & -\dfrac{\nu_{12}}{E_1} & 0\\[12pt]
-\dfrac{\nu_{12}}{E_1} & \dfrac{1}{E_2} & 0\\[12pt]
0 & 0 & \dfrac{1}{G_{12}}
\end{bmatrix}
```

<!-- code: reduced_compliance -->

## 2. Rotation (`rotation.py`)

With $`m = \cos\theta`$ and $`n = \sin\theta`$, computed by `stress_transformation` and `strain_transformation` (Eqs. 4.57–4.62):

```math
\mathbf{T}_\sigma = \begin{bmatrix} m^2 & n^2 & 2mn\\ n^2 & m^2 & -2mn\\ -mn & mn & m^2-n^2 \end{bmatrix},
\qquad
\mathbf{T}_\varepsilon = \begin{bmatrix} m^2 & n^2 & mn\\ n^2 & m^2 & -mn\\ -2mn & 2mn & m^2-n^2 \end{bmatrix}
```

Both map laminate-axis values (x, y) to fiber-axis values (1, 2). The factor of 2 sits in the third column of $`\mathbf{T}_\sigma`$ and in the third row of $`\mathbf{T}_\varepsilon`$, because shear is engineering shear.

<!-- code: stress_transformation, strain_transformation -->

Transformed stiffness (Eq. 4.67), computed by `transformed_reduced_stiffness`:

```math
\bar{\mathbf{Q}} = \mathbf{T}_\sigma^{-1}\,\mathbf{Q}\,\mathbf{T}_\varepsilon,
\qquad
\mathbf{T}_\sigma^{-1}(\theta) = \mathbf{T}_\sigma(-\theta)
```

<!-- code: transformed_reduced_stiffness -->

Transformed compliance: rotate stress into fiber axes, apply $`\mathbf{S}`$, and rotate the strain back. Computed by `transformed_compliance`:

```math
\bar{\mathbf{S}} = \mathbf{T}_\varepsilon^{-1}\,\mathbf{S}\,\mathbf{T}_\sigma,
\qquad
\mathbf{T}_\varepsilon^{-1}(\theta) = \mathbf{T}_\varepsilon(-\theta),
\qquad
\bar{\mathbf{S}} = \bar{\mathbf{Q}}^{-1}
```

It is built from $`\mathbf{S}`$ rather than by inverting $`\bar{\mathbf{Q}}`$, so $`\bar{\mathbf{S}}\,\bar{\mathbf{Q}} = \mathbf{I}`$ is an independent check.

<!-- code: transformed_compliance -->

## 3. Laminate stiffness (`laminate.py`)

Ply boundaries, computed by `ply_interfaces`:

```math
h = \sum_{k=1}^{N} t_k, \qquad z_0 = -\frac{h}{2}, \qquad z_k = z_{k-1} + t_k
```

<!-- code: ply_interfaces -->

Classical laminate theory assumes strain varies linearly through the thickness, so the stress in ply $`k`$ is:

```math
\boldsymbol{\varepsilon}(z) = \boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa},
\qquad
\boldsymbol{\sigma}_k(z) = \bar{\mathbf{Q}}_k\left(\boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa}\right)
```

Integrating stress and stress times $`z`$ through the thickness gives the force and moment per unit width:

```math
\mathbf{N} = \mathbf{A}\,\boldsymbol{\varepsilon}^0 + \mathbf{B}\,\boldsymbol{\kappa},
\qquad
\mathbf{M} = \mathbf{B}\,\boldsymbol{\varepsilon}^0 + \mathbf{D}\,\boldsymbol{\kappa}
```

Each ply contributes through the integrals of 1, $`z`$ and $`z^2`$, which give the $`\tfrac12`$ and $`\tfrac13`$ factors. Computed by `abd_matrices` (Eq. 7.20):

```math
\mathbf{A} = \sum_{k=1}^{N} \bar{\mathbf{Q}}_k\,(z_k - z_{k-1}),
\qquad
\mathbf{B} = \frac12\sum_{k=1}^{N} \bar{\mathbf{Q}}_k\,(z_k^2 - z_{k-1}^2),
\qquad
\mathbf{D} = \frac13\sum_{k=1}^{N} \bar{\mathbf{Q}}_k\,(z_k^3 - z_{k-1}^3)
```

Units: A in N/m, B in N, D in N·m. The code counts plies from 0, so ply `k` spans `z[k]` to `z[k + 1]`.

<!-- code: abd_matrices -->

## 4. Response to loads (`response.py`)

Loads are per unit width. For a coupon of width $`w`$ carrying a load $`P`$ along $`x`$, $`N_x = P/w`$.

Mid-plane strain and curvature, computed by `abd_matrix` and `midplane_response`. The system is solved directly, without forming the inverse:

```math
\begin{bmatrix}\mathbf{A} & \mathbf{B}\\ \mathbf{B} & \mathbf{D}\end{bmatrix}
\begin{bmatrix}\boldsymbol{\varepsilon}^0\\ \boldsymbol{\kappa}\end{bmatrix}
= \begin{bmatrix}\mathbf{N}\\ \mathbf{M}\end{bmatrix}
```

<!-- code: abd_matrix, midplane_response -->

The inverted ABD matrix gives deformation directly from loads. Its blocks are computed by `abd_compliance` (Eqs. 7.27-7.28, where the lower-left block $`\mathbf{c} = \mathbf{b}^{T}`$); some texts write them as $`\boldsymbol{\alpha}`$, $`\boldsymbol{\beta}`$ and $`\boldsymbol{\delta}`$:

```math
\begin{bmatrix}\boldsymbol{\varepsilon}^0\\ \boldsymbol{\kappa}\end{bmatrix}
= \begin{bmatrix}\mathbf{a} & \mathbf{b}\\ \mathbf{b}^{T} & \mathbf{d}\end{bmatrix}
\begin{bmatrix}\mathbf{N}\\ \mathbf{M}\end{bmatrix},
\qquad
\begin{bmatrix}\mathbf{a} & \mathbf{b}\\ \mathbf{b}^{T} & \mathbf{d}\end{bmatrix}
= \begin{bmatrix}\mathbf{A} & \mathbf{B}\\ \mathbf{B} & \mathbf{D}\end{bmatrix}^{-1}
```

Units: a in m/N, b in 1/N, d in 1/(N·m). Here the inverse is the result itself, so it is formed explicitly. For a symmetric laminate $`\mathbf{b} = 0`$, $`\mathbf{a} = \mathbf{A}^{-1}`$ and $`\mathbf{d} = \mathbf{D}^{-1}`$.

<!-- code: abd_compliance -->

### Known forces and prescribed curvature

When all three force resultants and all three curvatures are known, the moments
are unknown. Rearranging the same constitutive equations gives:

```math
\mathbf{A}\,\boldsymbol{\varepsilon}^0 = \mathbf{N} - \mathbf{B}\,\boldsymbol{\kappa},
\qquad
\mathbf{M} = \mathbf{B}\,\boldsymbol{\varepsilon}^0 + \mathbf{D}\,\boldsymbol{\kappa}
```

Computed by `prescribed_curvature_response`, using a direct linear solve rather
than an explicit inverse. Setting every curvature to zero enforces flatness in
this CLT model. The result is the moment resultant applied to the laminate, not
the opposite reaction on a fixture. No specimen width is needed for resultants
per unit width. Zero curvature alone does not fix rigid-body displacement or
rotation, and this operation does not design supports. Mechanical loading only.

The constitutive basis is also given in [NASA RP-1351, Section III.D, equations 48-51](https://ntrs.nasa.gov/api/citations/19950009349/downloads/19950009349.pdf#page=29).
This operation uses the repository's sign and bottom-first stacking conventions;
source diagrams may choose a different positive thickness direction.

The engine applies the solved moments and known forces to `midplane_response`
and compares the recovered deformation with the target curvature and calculated
strain. This forward check is computed by `forward_verification`, which also
checks mixed conditions below. It rejects the result if any component fails
either check:

```math
|\varepsilon^{0,\mathrm{check}}_i-\varepsilon^0_i|
\le 10^{-12}+10^{-9}|\varepsilon^0_i|,
\qquad
|\kappa^{\mathrm{check}}_i-\kappa_i|
\le 10^{-9}\,\mathrm{m}^{-1}+10^{-9}|\kappa_i|
```

These are numerical acceptance tolerances (ADR-0013), not a bound on physical
model error. Reported residuals are recovered minus reference values. Both solves
share stiffness code; their agreement is a consistency check. Separate analytical
and stress-integration tests supply additional verification. Severe conditioning
and experimental accuracy remain unestablished.

<!-- code: prescribed_curvature_response, forward_verification -->

Two constructed analytical cases isolate this operation. For two equally thick
0/90 plies with zero major Poisson ratio, the in-plane matrices are diagonal:

```math
A_{11}=A_{22}=(E_1+E_2)t,\qquad A_{66}=2G_{12}t,
\qquad B_{11}=-B_{22}=\frac{(E_2-E_1)t^2}{2},\qquad B_{66}=0
```

At zero curvature, each strain is the corresponding force divided by its diagonal
A entry, and each moment is the corresponding B entry times strain. A second
case uses a single 0-degree ply: B is zero and
$`\mathbf{D}=\operatorname{diag}(E_1,E_2,G_{12})h^3/12`$ when the Poisson ratio is zero.
The case files record constructed constants and loading, not measured properties
or a course solution. Their expected values come from these scalar equations.

### Mixed load and deformation conditions

Many problems fix some loads and some deformations: a lamina kept rectangular
($`\gamma_{xy} = 0`$ under known normal stresses), a coupon between rigid walls
($`\varepsilon_y = 0`$), or a cured laminate held flat in one direction only. For each of
the six pairs $`(N_x, \varepsilon^0_x)`$, $`(N_y, \varepsilon^0_y)`$, $`(N_{xy}, \gamma^0_{xy})`$,
$`(M_x, \kappa_x)`$, $`(M_y, \kappa_y)`$ and $`(M_{xy}, \kappa_{xy})`$ exactly one quantity is
known. A force may be given as the average stress through the thickness, $`\sigma = N/h`$.

With $`\mathbf{K}`$ the 6×6 ABD matrix, $`\mathbf{d} = [\boldsymbol{\varepsilon}^0; \boldsymbol{\kappa}]`$,
$`\mathbf{F}`$ the mechanical resultants and $`\mathbf{F}^T`$ the thermal ones (zero without a
temperature change), the total relation is $`\mathbf{F} + \mathbf{F}^T = \mathbf{K}\,\mathbf{d}`$.
Splitting its rows into those with a known load (L) and those with a known
deformation (D) gives the unknowns, computed by `mixed_response`:

```math
\mathbf{K}_{LL}\,\mathbf{d}_L = \mathbf{F}_L + \mathbf{F}^T_L - \mathbf{K}_{LD}\,\mathbf{d}_D,
\qquad
\mathbf{F}_D = \mathbf{K}_{DL}\,\mathbf{d}_L + \mathbf{K}_{DD}\,\mathbf{d}_D - \mathbf{F}^T_D
```

All loads known is the forward solve above; known forces and curvatures is the
prescribed-curvature operation. The same forward check must recover the deformation
from the total loads before a result is returned (ADR-0016).

<!-- code: mixed_response -->

### Ply surface recovery

Strain and stress on the bottom and top face of every ply, computed by `ply_surfaces`:

```math
\boldsymbol{\varepsilon}_{xy} = \boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa},
\qquad
\boldsymbol{\sigma}_{xy} = \bar{\mathbf{Q}}_k\,\boldsymbol{\varepsilon}_{xy},
\qquad
\boldsymbol{\varepsilon}_{12} = \mathbf{T}_\varepsilon\,\boldsymbol{\varepsilon}_{xy},
\qquad
\boldsymbol{\sigma}_{12} = \mathbf{T}_\sigma\,\boldsymbol{\sigma}_{xy} = \mathbf{Q}\,\boldsymbol{\varepsilon}_{12}
```

Strain is continuous across ply interfaces; stress jumps between plies. Stress is linear through each ply, so its largest value is on a face. That is why both faces are reported.

<!-- code: ply_surfaces -->

## 5. Failure (`failure.py`)

The strength ratio $`R`$ is the factor on all applied loads at which a criterion is first reached. Daniel and Ishai call it the safety factor $`S_f`$. The analysis is linear, so stresses scale with the load.

Maximum stress, computed by `max_stress_ratio`. A component that is zero or of the other sign sets no limit:

```math
R = \min\left\{ \frac{F_{1t}}{\sigma_1}\Big|_{\sigma_1>0},\; \frac{F_{1c}}{-\sigma_1}\Big|_{\sigma_1<0},\; \frac{F_{2t}}{\sigma_2}\Big|_{\sigma_2>0},\; \frac{F_{2c}}{-\sigma_2}\Big|_{\sigma_2<0},\; \frac{F_6}{|\tau_{12}|} \right\}
```

<!-- code: max_stress_ratio -->

Maximum strain, computed by `max_strain_ratio` (Daniel & Ishai Eq. 6.6), uses the mechanical strain in fiber axes, $`\boldsymbol{\varepsilon}_{12} = \mathbf{S}\,\boldsymbol{\sigma}_{12}`$, which with a temperature change excludes the free thermal strain, against five strain limits:

```math
R = \min\left\{ \frac{\varepsilon_{1t}^{u}}{\varepsilon_1}\Big|_{\varepsilon_1>0},\; \frac{\varepsilon_{1c}^{u}}{-\varepsilon_1}\Big|_{\varepsilon_1<0},\; \frac{\varepsilon_{2t}^{u}}{\varepsilon_2}\Big|_{\varepsilon_2>0},\; \frac{\varepsilon_{2c}^{u}}{-\varepsilon_2}\Big|_{\varepsilon_2<0},\; \frac{\gamma_{12}^{u}}{|\gamma_{12}|} \right\}
```

The limits are measured values given explicitly, or, by a stated choice in the case (`strain_limits = "from-strengths"`), strength divided by modulus, computed by `strain_limits_from_strengths` (ADR-0021). The engine never derives them on its own. Maximum strain and maximum stress differ in a laminate because $`\varepsilon_1 = (\sigma_1 - \nu_{12}\sigma_2)/E_1`$ couples the two normal stresses.

<!-- code: max_strain_ratio, strain_limits_from_strengths -->

Tsai-Hill (Eq. 6.16), computed by `tsai_hill_index` and `tsai_hill_ratio`:

```math
\mathrm{FI} = \left(\frac{\sigma_1}{X}\right)^2 - \frac{\sigma_1\sigma_2}{X^2} + \left(\frac{\sigma_2}{Y}\right)^2 + \left(\frac{\tau_{12}}{F_6}\right)^2,
\qquad X = \begin{cases} F_{1t} & \sigma_1 \ge 0 \\ F_{1c} & \sigma_1 < 0 \end{cases},\quad
Y = \begin{cases} F_{2t} & \sigma_2 \ge 0 \\ F_{2c} & \sigma_2 < 0 \end{cases},
\qquad R = \frac{1}{\sqrt{\mathrm{FI}}}
```

The index is a homogeneous quadratic, so scaling every load by $`R`$ scales it by $`R^2`$ and the sign selection does not change: $`R = 1/\sqrt{\mathrm{FI}}`$. This is the textbook's convention for the mixed-sign case; other implementations choose differently, as the Tsai-Hill card of our website's physics library also notes.

<!-- code: tsai_hill_index, tsai_hill_ratio -->

Tsai-Wu (Eqs. 6.29–6.40), computed by `tsai_wu_ratio`:

```math
f_1\sigma_1 + f_2\sigma_2 + f_{11}\sigma_1^2 + f_{22}\sigma_2^2 + f_{66}\tau_{12}^2 + 2f_{12}\sigma_1\sigma_2 = 1
```

```math
\begin{gathered}
f_1 = \frac{1}{F_{1t}} - \frac{1}{F_{1c}}, \qquad
f_2 = \frac{1}{F_{2t}} - \frac{1}{F_{2c}}, \qquad
f_{66} = \frac{1}{F_6^2},\\[6pt]
f_{11} = \frac{1}{F_{1t}F_{1c}}, \qquad
f_{22} = \frac{1}{F_{2t}F_{2c}}, \qquad
f_{12} = f_{12}^{*}\sqrt{f_{11}f_{22}}
\end{gathered}
```

The interaction term $`f_{12}^{*}`$ must be measured or explicitly assumed, and must lie between −1 and 1. Eq. 6.40 suggests $`-\tfrac12`$. Scaling every stress by $`R`$ gives a quadratic (Eqs. 6.57–6.59):

```math
aR^2 + bR - 1 = 0, \qquad
a = f_{11}\sigma_1^2 + f_{22}\sigma_2^2 + f_{66}\tau_{12}^2 + 2f_{12}\sigma_1\sigma_2, \qquad
b = f_1\sigma_1 + f_2\sigma_2
```

```math
R = \frac{-b + \sqrt{b^2 + 4a}}{2a} = \frac{2}{b + \sqrt{b^2 + 4a}}
```

The code uses the second form, which avoids subtraction in the numerator when $`b > 0`$. It is algebraically equivalent to the first form; extreme numerical conditioning is not established by the current reference cases.

<!-- code: tsai_wu_ratio -->

Margin of safety for a required factor of safety $`FS \ge 1`$, computed by `margin_of_safety`:

```math
MS = \frac{R}{FS} - 1, \qquad \text{pass when } MS \ge 0
```

<!-- code: margin_of_safety -->

First-ply failure, computed by `first_ply_failure`:

```math
R_{\text{FPF}} = \min_{k,\ \text{faces}} R\big(\boldsymbol{\sigma}_{12}\big),
\qquad
\mathbf{N}_{\text{FPF}} = R_{\text{FPF}}\,\mathbf{N},
\qquad
\mathbf{M}_{\text{FPF}} = R_{\text{FPF}}\,\mathbf{M}
```

First-ply failure is the onset of cracking in one ply, not the laminate's ultimate strength.

<!-- code: first_ply_failure -->

### Fixed and variable loading

Often only part of the loading grows: the residual stress of a temperature change stays,
and a problem may hold some loads fixed. The stress at failure is then
$`\boldsymbol{\sigma}_s + R\,\boldsymbol{\sigma}_v`$, where $`\boldsymbol{\sigma}_s`$ comes from the
fixed loads and the temperature change, and $`\boldsymbol{\sigma}_v`$ from the variable loads
(Daniel and Ishai Section 9.8, Eq. 9.25, which holds the hygrothermal stresses fixed).
Both parts are linear in their loads, so they superpose exactly.

Maximum stress, computed by `max_stress_ratio_combined`. For each component, with tensile
limit $`F_t`$ and compressive limit $`F_c`$ ($`F_6`$ for both in shear):

```math
R = \frac{F_t - \sigma_s}{\sigma_v}\ \ (\sigma_v > 0),
\qquad
R = \frac{-F_c - \sigma_s}{\sigma_v}\ \ (\sigma_v < 0),
\qquad
R = 0 \ \text{ when } \sigma_s \text{ alone reaches a limit}
```

and the smallest over the components governs.

<!-- code: max_stress_ratio_combined -->

Maximum strain with fixed and variable loading, computed by `max_strain_ratio_combined`, has the same form with the mechanical strains $`\boldsymbol{\varepsilon}_s + R\,\boldsymbol{\varepsilon}_v`$ in place of the stresses.

<!-- code: max_strain_ratio_combined -->

Tsai-Hill with fixed and variable loading, computed by `tsai_hill_ratio_combined`: substituting $`\boldsymbol{\sigma}_s + R\,\boldsymbol{\sigma}_v`$ gives $`aR^2 + bR + c = 0`$ with the bilinear form of Eq. 6.16, as for Tsai-Wu below. Because $`X`$ and $`Y`$ depend on the signs of the stresses at failure, which a fixed stress of one sign and a variable stress of the other can change along the path, the engine solves the quadratic for each of the four sign choices and keeps a root only when the stress at that root has the signs assumed; the smallest such root governs.

<!-- code: tsai_hill_ratio_combined -->

Tsai-Wu, computed by `tsai_wu_ratio_combined`. Substituting $`\boldsymbol{\sigma}_s + R\,\boldsymbol{\sigma}_v`$
into the criterion gives a quadratic (Eqs. 9.26-9.27):

```math
\begin{gathered}
aR^2 + bR + c = 0, \qquad
a = q(\boldsymbol{\sigma}_v, \boldsymbol{\sigma}_v),\\[6pt]
b = f_1\sigma_{v1} + f_2\sigma_{v2} + 2\,q(\boldsymbol{\sigma}_s, \boldsymbol{\sigma}_v), \qquad
c = f_1\sigma_{s1} + f_2\sigma_{s2} + q(\boldsymbol{\sigma}_s, \boldsymbol{\sigma}_s) - 1
\end{gathered}
```

```math
q(\mathbf{x}, \mathbf{y}) = f_{11}x_1y_1 + f_{22}x_2y_2 + f_{66}x_6y_6 + f_{12}(x_1y_2 + x_2y_1),
\qquad
R = \frac{-2c}{b + \sqrt{b^2 - 4ac}}
```

With $`c < 0`$ (the fixed stresses alone do not reach the criterion) and $`a \ge 0`$, this is the
single positive root; $`c \ge 0`$ gives $`R = 0`$. With no fixed stress, $`c = -1`$ and both
criteria reduce to the mechanical-only ratios above.

<!-- code: tsai_wu_ratio_combined -->

First-ply failure under fixed and variable loading, computed by `first_ply_failure_combined`,
checks both faces of every ply and reports the loads at failure:

```math
R_{\text{FPF}} = \min_{k,\ \text{faces}} R\big(\boldsymbol{\sigma}_{s}, \boldsymbol{\sigma}_{v}\big),
\qquad
\mathbf{N}_{\text{FPF}} = \mathbf{N}_s + R_{\text{FPF}}\,\mathbf{N}_v,
\qquad
\mathbf{M}_{\text{FPF}} = \mathbf{M}_s + R_{\text{FPF}}\,\mathbf{M}_v
```

Stress is linear through each ply in both parts. For maximum stress each limit's ratio is
then monotonic between the faces, so the faces govern. For Tsai-Wu, checking the faces
follows the mechanical-only check and common practice; it is not proven here that no
interior point is lower. When a case gives no fixed loads, its mechanical loads are
variable and only a temperature change stays fixed (ADR-0017).

<!-- code: first_ply_failure_combined -->

## 6. Laminate engineering constants (`engineering.py`)

The in-plane compliance $`\mathbf{a}`$ is the top-left 3×3 block of the inverted ABD matrix, so an unsymmetric laminate is free to bend as it stretches (Section 7.12.3). For a symmetric laminate $`\mathbf{a} = \mathbf{A}^{-1}`$. Computed by `engineering_constants` (Eq. 7.84):

```math
\begin{gathered}
\bar E_x = \frac{1}{h\,a_{11}}, \qquad
\bar E_y = \frac{1}{h\,a_{22}}, \qquad
\bar G_{xy} = \frac{1}{h\,a_{66}},\\[6pt]
\bar\nu_{xy} = -\frac{a_{21}}{a_{11}}, \qquad
\bar\nu_{yx} = -\frac{a_{12}}{a_{22}}, \qquad
\bar\eta_{xs} = \frac{a_{61}}{a_{11}}, \qquad
\bar\eta_{ys} = \frac{a_{62}}{a_{22}}
\end{gathered}
```

<!-- code: engineering_constants -->

## 7. Temperature change (`thermal.py`)

A uniform temperature change $`\Delta T`$ (in K, the same number as a change in °C) gives each ply a free thermal strain $`\boldsymbol{\alpha}\,\Delta T`$. The expansion coefficients $`\alpha_1`$ and $`\alpha_2`$ are strains per kelvin, so they rotate into laminate axes like strain (Eqs. 8.10-8.12). Computed by `thermal_expansion_xy`:

```math
\begin{bmatrix}\alpha_x\\ \alpha_y\\ \alpha_{xy}\end{bmatrix}
= \mathbf{T}_\varepsilon^{-1}\begin{bmatrix}\alpha_1\\ \alpha_2\\ 0\end{bmatrix}
= \begin{bmatrix}\alpha_1 m^2 + \alpha_2 n^2\\ \alpha_1 n^2 + \alpha_2 m^2\\ 2(\alpha_1 - \alpha_2)\,mn\end{bmatrix},
\qquad
\mathbf{T}_\varepsilon^{-1}(\theta) = \mathbf{T}_\varepsilon(-\theta)
```

$`\alpha_{xy}`$ is an engineering shear coefficient, like $`\gamma_{xy}`$.

<!-- code: thermal_expansion_xy -->

A ply is stressed only by the strain it is forced to take beyond its free thermal strain (Eq. 8.16):

```math
\boldsymbol{\sigma}_k(z) = \bar{\mathbf{Q}}_k\left(\boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa} - \boldsymbol{\alpha}_k\,\Delta T\right)
```

Integrating through the thickness, as for A, B and D, moves the thermal terms to the load side. The thermal force and moment resultants (Eqs. 8.18 and 8.20, without moisture) are computed by `thermal_resultants`:

```math
\mathbf{N}^T = \Delta T\sum_{k=1}^{N}\bar{\mathbf{Q}}_k\,\boldsymbol{\alpha}_k\,(z_k - z_{k-1}),
\qquad
\mathbf{M}^T = \frac{\Delta T}{2}\sum_{k=1}^{N}\bar{\mathbf{Q}}_k\,\boldsymbol{\alpha}_k\,(z_k^2 - z_{k-1}^2)
```

They are the resultants that would hold every ply at its free thermal strain, not applied loads.

<!-- code: thermal_resultants -->

Mid-plane strain and curvature under mechanical loads and a temperature change (Eq. 8.25), computed by `thermomechanical_response`:

```math
\begin{bmatrix}\mathbf{A} & \mathbf{B}\\ \mathbf{B} & \mathbf{D}\end{bmatrix}
\begin{bmatrix}\boldsymbol{\varepsilon}^0\\ \boldsymbol{\kappa}\end{bmatrix}
= \begin{bmatrix}\mathbf{N} + \mathbf{N}^T\\ \mathbf{M} + \mathbf{M}^T\end{bmatrix}
```

With no mechanical load, a symmetric laminate has $`\mathbf{M}^T = 0`$ and stays flat, while an unsymmetric one warps.

<!-- code: thermomechanical_response -->

Ply strain and stress on each face, computed by `thermal_ply_surfaces`, follow the stress equation above. The reported strains are total strains $`\boldsymbol{\varepsilon}^0 + z\,\boldsymbol{\kappa}`$, as a strain gauge would read them.

<!-- code: thermal_ply_surfaces -->

When strains or curvatures are prescribed instead of loads, the mechanical loads are the total resultants minus the thermal ones: $`\mathbf{N} = \mathbf{A}\boldsymbol{\varepsilon}^0 + \mathbf{B}\boldsymbol{\kappa} - \mathbf{N}^T`$ and $`\mathbf{M} = \mathbf{B}\boldsymbol{\varepsilon}^0 + \mathbf{D}\boldsymbol{\kappa} - \mathbf{M}^T`$. The mechanical-only functions are unchanged. A temperature change applies only where it is given explicitly (ADR-0014).

These are the equations of Daniel and Ishai Chapter 8 (printed pp. 212-217) with the moisture terms omitted; Eq. 8.20 writes the moment integral as the ply's mid-plane height times its thickness, which equals $`(z_k^2 - z_{k-1}^2)/2`$. With $`\Delta T = 1`$ and no load, the mid-plane strains are the laminate expansion coefficients (Eq. 8.33). The committed validation cases check this path against closed forms: a cooled cross-ply under a fixed and a growing load (`constructed-cross-ply-cooling-first-ply-failure`) and a two-material laminate under load and cooling (`constructed-two-material-laminate-cooling`). The course's answer keys for curing stresses, an unsymmetric cure and laminate expansion coefficients are checked on the founder's machine only, since they stay off the repository (ADR-0042).

Failure ratios with a temperature change hold the residual stress fixed and scale only the mechanical loads, as described under "Fixed and variable loading" (ADR-0017).

With a temperature change and no load at all, there is no mechanical load to scale. The laminate is free, and with $`\mathbf{N} = \mathbf{M} = \mathbf{0}`$ the mid-plane strain and curvature, the mechanical strain $`\boldsymbol{\varepsilon} - \boldsymbol{\alpha}\,\Delta T`$ in every ply and so its stress are all proportional to $`\Delta T`$. The strength ratio of that residual stress is then the factor on the temperature change itself, and the first ply fails at

```math
\Delta T_{\mathrm{FPF}} = R\,\Delta T ,
```

computed by `first_ply_failure_thermal`. A laminate whose plies all expand alike (one material at one angle) is free and unstressed; its stress, a round-off of some $`10^{-17}`$ of what a restrained ply would carry, is refused rather than read as a factor.

<!-- code: first_ply_failure_thermal -->

## 8. Plate buckling (`buckling.py`)

<!-- also: buckling edge, edges free to move in plane, simply supported free in plane, skin bay between stringers, spar web -->

A midplane-symmetric laminate ($`\mathbf{B} = 0`$) as a rectangular plate $`0 \le x \le a`$, $`0 \le y \le b`$, simply supported on all four edges, under uniform in-plane resultants. The engine reports the load factor $`\lambda`$ on reference resultants $`(N_x, N_y, N_{xy})`$, tension positive, at which a slightly bent shape is first in equilibrium. Unsymmetric laminates are refused (Whitney, *Structural Analysis of Laminated Anisotropic Plates*, 1987, Chapter 7 treats specific classes; not implemented).

Specially orthotropic laminates ($`D_{16} = D_{26} = 0`$) without shear, computed by `navier_buckling` (Whitney Section 5.5, Eq. 5.72). With $`\alpha_m = m\pi/a`$ and $`\beta_n = n\pi/b`$, the mode $`w = W \sin\alpha_m x \sin\beta_n y`$ satisfies the governing equation and the simply supported conditions exactly, and

```math
\lambda_{mn} = \frac{D_{11}\alpha_m^4 + 2(D_{12} + 2D_{66})\alpha_m^2\beta_n^2 + D_{22}\beta_n^4}{-N_x\alpha_m^2 - N_y\beta_n^2},
\qquad \lambda_{cr} = \min_{m,n \ge 1} \lambda_{mn}
```

over the modes the load compresses (positive denominator). The course formula sheet writes the same with $`N_y = kN_x`$.

<!-- code: navier_buckling -->

The simply supported edge of these results, and of the buckling charts, holds the plate out of its plane and leaves it free to turn about the edge and to move in its plane, so that the reference resultants stay uniform up to buckling: on $`x = 0, a`$, $`w = 0`$ and $`M_x = 0`$, and no in-plane force is taken. A part's finite element setup names that edge "simply supported, free in plane" (FEA theory, Section 15.4; ADR-0169 amendment 18): held out of the wall's plane and against the turn along the edge, free to slide in the plane. A skin bay between stringers or a spar web is held so for its buckling, with a squeeze on one end met by the same load on the other; a support that also held each edge along its own line would carry part of the squeeze through the sides that run along it, and the plate would not be loaded as these results assume.

General symmetric laminates, or shear, computed by `ritz_buckling` (Whitney Sections 6.5 and 6.6, Eq. 6.38; the Galerkin and Ritz forms coincide for this series). With $`w = \sum_{m,n=1}^{M} W_{mn}\sin\alpha_m x \sin\beta_n y`$, the bending energy $`\tfrac12\int \boldsymbol{\kappa}^T\mathbf{D}\boldsymbol{\kappa}\,dA`$ and the work of the in-plane loads give

```math
\mathbf{K}\,\mathbf{w} = \lambda\,\mathbf{G}\,\mathbf{w}
```

```math
\begin{aligned}
K_{ij} = \int \big[\, & D_{11}w_{i,xx}w_{j,xx} + D_{12}(w_{i,xx}w_{j,yy} + w_{i,yy}w_{j,xx}) + D_{22}w_{i,yy}w_{j,yy} + 4D_{66}w_{i,xy}w_{j,xy} \\
& + 2D_{16}(w_{i,xx}w_{j,xy} + w_{i,xy}w_{j,xx}) + 2D_{26}(w_{i,yy}w_{j,xy} + w_{i,xy}w_{j,yy})\,\big]\,dA
\end{aligned}
```

```math
G_{ij} = -\int \big[N_x w_{i,x}w_{j,x} + N_y w_{i,y}w_{j,y} + N_{xy}(w_{i,x}w_{j,y} + w_{i,y}w_{j,x})\big]\,dA
```

The integrals are products of one-dimensional sine and cosine integrals, which are closed forms; the $`D_{16}`$, $`D_{26}`$ and $`N_{xy}`$ terms couple modes whose $`m`$ or $`n`$ differ by an odd number. $`\mathbf{K}`$ is positive definite, so the problem is reduced by its Cholesky factor to a symmetric eigenproblem and the smallest positive $`\lambda`$ governs. The series satisfies only the geometric boundary conditions, so $`\lambda`$ converges from above and the case must state the number of terms (ADR-0022). With $`D_{16} = D_{26} = N_{xy} = 0`$ the equations uncouple and reproduce the closed form. The orthotropic closed form is reported beside the series result; it is nonconservative for angle-ply plates (Whitney Section 6.5). The choice between the closed form and the series, and the refusal of unsymmetric laminates, is computed by `plate_buckling`.

<!-- code: ritz_buckling, plate_buckling -->

### A long plate

A plate many widths long buckles in waves about as long as it is wide, and a sine series of few terms along it cannot follow them: with 12 terms a pressed isotropic plate of 22 widths reads 1.4 times too high, and one of 40 widths 3.3 times. Far from its short edges such a plate buckles in one wave of any length along $`x`$, computed by `strip_buckling`:

```math
w = \mathrm{Re}\Big[e^{i\alpha x}\sum_{n} W_n \sin\frac{n\pi y}{b}\Big], \qquad
\mathbf{K}(\alpha)\,\mathbf{W} = \lambda\,\mathbf{G}(\alpha)\,\mathbf{W}, \qquad \lambda = \min_{\alpha} \lambda(\alpha)
```

with $`W_n`$ complex and the integrals above taken across the plate, $`D_{16}`$, $`D_{26}`$, $`N_{xy}`$ and a core's shear (below) with them. The lowest is taken over $`\alpha = 0`$ and 241 half-waves from 0.02 to 20 widths. For an isotropic plate it gives $`k = 4.00`$ pressed and 5.34 sheared, and under both the known curve $`R_c + R_s^2 = 1`$ within 0.2 % (Timoshenko and Gere, *Theory of Elastic Stability*, 2nd ed., 1961, Chapter 9). The lowest may also be taken over the half-waves no longer than a given length, for a buckle that has no more room. A plate of a finite length on four simple supports buckles at or above it. Like the double sine series it leaves out a rotation that is the same all across the plate, and reads up to 14 % high on a soft core whose faces' plies all lean one way.

<!-- code: strip_buckling -->

### A soft core

The plate above is taken as stiff in transverse shear. A sandwich on a light foam is not: its faces slide over each other, and it buckles at a small part of the thin plate's load. Both solutions take the transverse shear stiffness $`S`$ (Section 12), the same in every direction. Allowed to shear, the normals turn by $`\boldsymbol\psi = (\psi_x, \psi_y)`$, the bending energy is that of $`\boldsymbol\psi`$ and the shear energy $`\tfrac12 S |\nabla w - \boldsymbol\psi|^2`$ per unit area. For one mode, with $`\mathbf{v} = (\alpha, \beta)`$ and

```math
\mathbf{K}_b = \begin{bmatrix} D_{11}\alpha^2 + D_{66}\beta^2 & (D_{12} + D_{66})\,\alpha\beta \\ (D_{12} + D_{66})\,\alpha\beta & D_{66}\alpha^2 + D_{22}\beta^2 \end{bmatrix},
```

eliminating $`\boldsymbol\psi`$ puts bending and shear in series, computed by `orthotropic_mode_stiffness`:

```math
\lambda(m, n) = \frac{\mathbf{v}^T\left(\mathbf{K}_b^{-1} + \mathbf{I}/S\right)^{-1}\mathbf{v}}{-N_x\alpha^2 - N_y\beta^2} .
```

As $`S \to \infty`$ the numerator is the thin plate's $`\mathbf{v}^T\mathbf{K}_b\mathbf{v}`$. For an isotropic plate it is $`P_0/(1 + P_0/S)`$ of each mode, Allen's Chapter 5. The series does the same with matrices: $`\mathbf{K}_b`$ over the series of $`\psi_x`$ and $`\psi_y`$, $`\mathbf{V}`$ from $`W_{mn}`$ to the slopes' coefficients, and, the shear energy of the coefficients being $`ab S/8`$ times the square of slope less rotation,

```math
\mathbf{K} = \mathbf{V}^T \mathbf{K}_b\left(\mathbf{I} + \frac{4}{S a b}\mathbf{K}_b\right)^{-1}\mathbf{V} .
```

In very short waves the bending no longer matters and only the core resists: the panel crimps at $`S`$ over the largest compression in any direction of its plane, whatever its size and edges, computed by `crimping_factor`:

```math
\lambda_{crimp} = \frac{S}{-\min\,\mathrm{eig}\begin{bmatrix} N_x & N_{xy} \\ N_{xy} & N_y \end{bmatrix}} .
```

No factor is ever above it; where it is the lowest there is no mode. The faces' own bending about their middles, which would stiffen the very shortest waves, is not in $`S`$, so the crimping load errs low for thick faces.

<!-- code: orthotropic_mode_stiffness, crimping_factor -->

Checks: Allen's closed form for a square isotropic sandwich, soft and stiff; the series against the closed form where both apply, and against the thin plate as $`S`$ grows (`engine/tests/test_buckling.py`). Against our own shell, which shares only the section's stiffness, on a flat 500 by 180 mm panel with $`[0/45/-45/0]`$ faces of IM7/8552 on 6 mm of core, its edges supported as the series': pressed, 6.67 against 6.73 on a stiff foam (45 % below the thin plate's) and 1.13 against 1.15 on a light one, whose thin plate's load would have been 12.2; sheared, 5.94 against 6.00 (`fea/tests/test_wing_core.py` keeps two such panels).

Checks: Whitney's four numerical results for $`D_{11}/D_{22} = 10`$ and $`(D_{12} + 2D_{66})/D_{22} = 1`$ (Eqs. 5.76, 5.81, 5.84, 5.87); the series against the closed form; a hand-computed cross-ply plate (validation case `constructed-cross-ply-plate-buckling`). No course answer key for buckling has been checked yet.

## 9. Lamina constants from fiber and matrix (`micromechanics.py`)

Everything above starts from the lamina constants $`E_1, E_2, G_{12}, \nu_{12}`$. This section estimates them from the fiber, the matrix and the fiber volume ratio $`V_f`$ ($`V_m = 1 - V_f`$, no voids), for continuous aligned fibers with a perfect bond, a transversely isotropic fiber ($`E_{1f}, E_{2f}, G_{12f}, \nu_{12f}`$) and an isotropic matrix ($`E_m, \nu_m`$, $`G_m = E_m / 2(1 + \nu_m)`$). The models are those of Daniel and Ishai, chapter 3 (2nd ed., 2006, pp. 46-57); the caller names the model for $`E_2`$ and for $`G_{12}`$ and, for Halpin-Tsai, the parameter $`\xi`$, so a case records exactly what was used (ADR-0003). Strengths and expansion coefficients are not predicted; when a case gives them they are attached to the lamina as measured values.

The fiber-direction modulus and the major Poisson's ratio follow from equal strain in fiber and matrix, the parallel (Voigt) model or rule of mixtures (Daniel and Ishai Eqs. 3.23 and 3.24, pp. 49-50), computed by `rule_of_mixtures`:

```math
E_1 = V_f E_{1f} + V_m E_m, \qquad \nu_{12} = V_f \nu_{12f} + V_m \nu_m
```

<!-- code: rule_of_mixtures -->

The transverse modulus and the in-plane shear modulus are matrix dominated and the simplest model assumes equal stress in fiber and matrix, the series (Reuss) model (Eqs. 3.29-3.30 for $`E_2`$ with $`E_{2f}`$, Eqs. 3.48-3.49 for $`G_{12}`$ with $`G_{12f}`$ and $`G_m`$; pp. 52 and 57), computed by `series_model`:

```math
\frac{1}{P} = \frac{V_f}{P_f} + \frac{V_m}{P_m}
```

<!-- code: series_model -->

The series model underestimates both. Daniel and Ishai (Eq. 3.31, p. 52) usually replace the matrix modulus in the transverse series model by the modulus of a matrix the fibers keep from contracting along them, computed by `constrained_matrix_modulus`; the series model with it is the `series_constrained` choice for $`E_2`$ (Eq. 3.32):

```math
E'_m = \frac{E_m}{1 - \nu_m^2}
```

<!-- code: constrained_matrix_modulus -->

The Halpin-Tsai relation interpolates between the series and parallel models with a reinforcing-efficiency parameter $`\xi`$ (Eq. 3.17, p. 48; for $`E_2`$ Eqs. 3.35-3.36, p. 53; for $`G_{12}`$ Eq. 3.50, p. 57), computed by `halpin_tsai`. $`\xi = 0`$ gives the series model and $`\xi \to \infty`$ the parallel one (Eqs. 3.19-3.20). Daniel and Ishai quote $`1 \le \xi \le 2`$ for $`E_2`$ (1 for hexagonal arrays of glass and carbon at high $`V_f`$, 2 for square arrays) and $`\xi = 1`$ for $`G_{12}`$; the value is an input, never assumed:

```math
\eta = \frac{P_f - P_m}{P_f + \xi P_m}, \qquad P = P_m\,\frac{1 + \xi\,\eta\,V_f}{1 - \eta\,V_f}
```

<!-- code: halpin_tsai -->

Shaffer's combined series-parallel model (Daniel and Ishai Eqs. 3.33-3.34, p. 52, and Problems 3.9 and 3.18) puts the column that holds the fiber, fiber and matrix in series, in parallel with the pure-matrix columns beside it. For a square array of square fibers in a cell of side $`L`$ the fiber side is $`a`$ with $`V_f = (a/L)^2`$, so the fiber column takes the width fraction $`\sqrt{V_f}`$ and within it the fiber the height fraction $`\sqrt{V_f}`$; the derivation of the closed form below is this repository's, since the book asks for it as a problem and prints no answer. It is computed by `combination_square_array` and applies to $`E_2`$ (with $`E_{2f}, E_m`$) and to $`G_{12}`$ (with $`G_{12f}, G_m`$):

```math
P = P_m\,(1 - \sqrt{V_f}) + \sqrt{V_f}\;\frac{P_f P_m}{P_m \sqrt{V_f} + P_f\,(1 - \sqrt{V_f})}
```

<!-- code: combination_square_array -->

The lamina is assembled from the named models, computed by `lamina_from_constituents`, which refuses an unnamed model, a Halpin-Tsai model without its $`\xi`$, an $`\xi`$ given for another model, and a volume ratio outside $`(0, 1)`$:

<!-- code: lamina_from_constituents -->

Not estimated here: strengths, expansion coefficients, $`E_3`$, $`G_{23}`$ and $`\nu_{23}`$, void content, discontinuous fibers, and the self-consistent and bounding methods of the same chapter.

## 10. Laminate description (`summary.py`)

The stack itself, before any load, as the response endpoint reports it beside the matrices (ADR-0059). Nothing here is new physics: each statement follows from the definitions of the laminate stiffness above and the textbook's classes of laminates (Daniel & Ishai Chapter 7). The thickness is the sum of the ply thicknesses, computed by `total_thickness`:

```math
h = \sum_{k=1}^{n} t_k
```

<!-- code: total_thickness -->

Three properties of the stacking are checked by `is_symmetric`, `is_antisymmetric` and `is_balanced`. A laminate is symmetric when ply $`k`$ and ply $`n - 1 - k`$ (counted from the bottom, ADR-0004) have the same material, fiber angle and thickness, the middle ply of an odd count mirroring itself; then $`\mathbf{B} = 0`$. It is antisymmetric when every such pair has the same material and thickness and opposite angles, and at least one pair is off axis: the antisymmetric angle-ply $`[\theta/-\theta/\theta/-\theta]`$, which has $`B_{16}`$ and $`B_{26}`$ but $`D_{16} = D_{26} = 0`$. It is balanced when every off-axis ply at $`+\theta`$ has a partner at $`-\theta`$ of the same material and thickness anywhere in the stack, plies at $`0`$ and $`90`$ needing none; then $`A_{16} = A_{26} = 0`$. A fiber at $`\theta`$ is the fiber at $`\theta + 180°`$, so angles compare modulo $`180°`$.

<!-- code: is_symmetric, is_antisymmetric, is_balanced -->

The kind of laminate is judged first on $`\mathbf{A}`$ and then on the angles, computed by `laminate_kind`: quasi-isotropic when $`\mathbf{A}`$ is isotropic to the tolerance,

```math
A_{11} = A_{22}, \qquad A_{16} = A_{26} = 0, \qquad A_{66} = \tfrac{1}{2}\left(A_{11} - A_{12}\right),
```

which the stacks $`[0/\pm 60]_s`$ and $`[0/\pm 45/90]_s`$ satisfy; otherwise unidirectional (one fiber angle), cross-ply (only $`0`$ and $`90`$), angle-ply (only $`+\theta`$ and $`-\theta`$), or general.

<!-- code: laminate_kind -->

Which couplings the matrices show is computed by `coupling_flags`. An entry counts as zero when its magnitude is at most $`10^{-9}`$ of its matrix's largest entry, the relative tolerance of the forward verification (ADR-0013): $`A_{16}`$ and $`A_{26}`$ against $`\max|A_{ij}|`$ (extension-shear coupling), $`D_{16}`$ and $`D_{26}`$ against $`\max|D_{ij}|`$ (bending-twisting coupling), and $`\mathbf{B}`$ against $`\max|A_{ij}|\,h/2`$, the size $`\mathbf{B}`$ would have if the whole stiffness sat on one face (extension-bending coupling); $`\mathbf{B}`$ is roundoff for a symmetric stack, so its own largest entry would be no scale. The same tolerance decides the kind above.

<!-- code: coupling_flags -->

The mass per unit area needs a density for every ply, computed by `areal_mass`; a ply whose material records none is named, and the value is left out rather than guessed (ADR-0003):

```math
m_A = \sum_{k=1}^{n} \rho_k\, t_k
```

<!-- code: areal_mass -->

All of it together, with the tolerance it used, is computed by `laminate_summary`.

<!-- code: laminate_summary -->

First-ply failure under the one loading given, every load scaling together with nothing held fixed and no temperature change, is computed by `first_ply_failure_summary` and `face_of`: maximum stress and Tsai-Hill whenever the plies have strengths, maximum strain only with strain limits and Tsai-Wu only with an explicit $`f_{12}^*`$ (the failure section above, ADR-0021), the others reported as not computed with the reason; each result names the criterion, the strength ratio $`R`$, the ply (1 at the bottom), the face of that ply, the governing mode and the loads at failure $`R\,[\mathbf{N}; \mathbf{M}]`$. Without a load, or with a ply that has no strengths, nothing is evaluated and the reason is stated.

<!-- code: first_ply_failure_summary, face_of -->

## 11. Fibre tow tension (`tow.py`)

The tension test of a resin-impregnated, consolidated carbon or graphite fibre tow, ASTM D4018-23 (ADR-0074). A tow is a strand, not a laminate: the resin holds the filaments together so they load evenly (§4.5), and the area that carries the force is the fibre's. Nothing in this section uses the laminate sections above. The standard is read in the licensed copy; its text is not in this repository (ADR-0018 amendment 1), so each equation below names its number for a reader with their own copy.

Everything is SI: masses in kg, lengths in m, densities in kg/m³, mass per unit length in kg/m, forces in N, stresses and moduli in Pa, strains absolute. The standard states its equations in g, m, g/cm³ and N and its strain limits in microstrain; the fea package converts at the boundary (ADR-0002).

The mass per unit length of the sized fibre (Eq 1) is computed by `mass_per_unit_length` from a specimen of mass $`W_1`$ and length $`L`$:

```math
\mathrm{MUL} = \frac{W_1}{L}
```

<!-- code: mass_per_unit_length -->

A density measured on sized fibre, corrected for the sizing (Eq 2), is computed by `fibre_density`; the correction $`k_c`$ is the laboratory's, found from repeated tests of sized and desized fibre (§12.2.2), and a desized or unsized sample needs none:

```math
\rho_f = \rho_{sf} - k_c
```

<!-- code: fibre_density -->

The resin content by weight of the impregnated, consolidated strand (Eq 3) is computed by `resin_content`; a strand no heavier than its fibre is refused:

```math
RC = 100\left(1 - \frac{\mathrm{MUL}}{\mathrm{MUL}_i}\right)
```

<!-- code: resin_content -->

The fibre's area, computed by `fibre_area`, is the mass per unit length over the density. Eqs 4 and 5 divide by it, and §11.3.6 sizes the preload with it:

```math
A = \frac{\mathrm{MUL}}{\rho_f}
```

<!-- code: fibre_area -->

The tensile strength from the maximum force $`P`$ (Eq 4) and the chord modulus from the forces $`P_l`$ and $`P_u`$ read at the chord's lower and upper strain (Eq 5, §11.3.11) are computed by `tow_strength` and `tow_chord_modulus`:

```math
\sigma = \frac{P\,\rho_f}{\mathrm{MUL}}, \qquad E = \frac{(P_u - P_l)\,\rho_f}{(\varepsilon_u - \varepsilon_l)\,\mathrm{MUL}}
```

<!-- code: tow_strength, tow_chord_modulus -->

The strains in $`E`$ are absolute. The standard multiplies Eq 5 by $`B = 10^{-3}`$ for a load in newtons to report GPa and lists $`\varepsilon_u`$ and $`\varepsilon_l`$ in microstrain; the two do not agree. With $`P`$ in N, $`\rho_f`$ in g/cm³ and MUL in g/m, $`P\rho_f/\mathrm{MUL}`$ is in MPa (Eq 4 with its factor $`A = 1`$); divided by a strain difference and multiplied by $`10^{-3}`$, it is in GPa only when the strains are absolute (0.005, not 5000). With microstrain the result is $`10^{6}`$ times too small. This is our reading, recorded in ADR-0074; `engine/tests/test_tow.py` works one case both ways.

The strains of the chord (Table 2) and the largest preload (Table 1) depend on the product's typical strain at failure $`\varepsilon_f`$, and are computed by `chord_strains` and `preload_strain`:

For a typical failure strain of at least 12000 microstrain the chord runs from 1000 to 6000 microstrain and the preload is at most 200 microstrain; from 6000 up to 12000, from 1000 to 3000 and at most 100; below 6000, from 500 to 1500 and at most 100. A failure strain on a bound takes the higher row.

<!-- code: chord_strains, preload_strain -->

The forces to plan a test with are computed by `planning_loads`: $`P = \varepsilon E A`$ at the preload strain and at the two chord strains, and $`P = \sigma A`$ at the strength, from a datasheet's modulus and strength (linear to failure). §11.3.6 asks for the preload to be found this way. A datasheet value left out leaves the forces that need it out.

<!-- code: planning_loads -->

A series of $`n`$ specimens is summarised by its mean, its sample standard deviation and its coefficient of variation in percent (Eqs 6 to 8), computed by `sample_statistics`. The deviation is computed in the two-pass form, equal in exact arithmetic to Eq 7 as printed, $`\sqrt{(\sum x_i^2 - n\bar{x}^2)/(n-1)}`$, without its loss of digits to cancellation:

```math
\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i, \qquad s_{n-1} = \sqrt{\frac{\sum_{i=1}^{n}(x_i - \bar{x})^2}{n - 1}}, \qquad CV = 100\,\frac{s_{n-1}}{\bar{x}}
```

<!-- code: sample_statistics -->

The checks of the record against the standard's clauses (gauge length, number of specimens, resin strain, speed) are the fea package's profile `standards/astm_d4018.py`; the engine only computes.

## 12. Sandwich panel (`sandwich.py`)

Two thin laminated faces on a core that carries no in-plane load (Zenkert, *An Introduction to Sandwich Construction*, 1995, Chapter 3). The core's in-plane stiffness is taken as zero, so it adds distance between the faces and nothing else. The stiffnesses are the sums of Section 3 over the face plies only, with $`z`$ measured from the mid-plane of the whole panel, computed by `sandwich_abd`:

```math
A_{ij} = \sum_{k \in \text{faces}} \bar{Q}_{ij}^{k}\,(z_k - z_{k-1}), \qquad
B_{ij} = \frac{1}{2}\sum_{k \in \text{faces}} \bar{Q}_{ij}^{k}\,(z_k^2 - z_{k-1}^2), \qquad
D_{ij} = \frac{1}{3}\sum_{k \in \text{faces}} \bar{Q}_{ij}^{k}\,(z_k^3 - z_{k-1}^3)
```

For two faces that mirror each other, each of membrane stiffness $`\mathbf{A}_f`$ and with its mid-plane at a distance $`d`$ from the panel's, $`\mathbf{A} = 2\mathbf{A}_f`$, $`\mathbf{B} = 0`$ and $`\mathbf{D} \approx 2 d^2 \mathbf{A}_f`$: the core multiplies the bending stiffness and leaves the membrane stiffness as it was. With a core of zero thickness the result is the laminate of the two faces.

<!-- code: sandwich_abd -->

The core carries the shear force across the panel, its shear stress even through it and falling to nothing across the thin faces, so the panel's transverse shear stiffness is

```math
S = \frac{G_c\,d^2}{c}
```

with $`G_c`$ the core's shear modulus, $`c`$ its thickness and $`d`$ the distance between the faces' middles (Allen, *Analysis and Design of Structural Sandwich Panels*, 1969, Chapter 2), computed by `core_shear_stiffness`. It enters the panel's buckling load (Section 8, "A soft core").

<!-- code: core_shear_stiffness -->

Not covered: the deflection the core's shear adds; face wrinkling; crushing and shear failure of the core.

## 13. Wing (`wing/`)

One side of a straight wing of constant chord with two spars, worked as a beam (ADR-0115). Axes: $`y`$ along the span from the root, $`x`$ along the chord from the leading edge, $`z`$ up. A layup's 0° direction is the span. Layups are symmetric, given by their outer half; the skin may have a core between its halves (Section 12). Sources for the beam theory: Megson, *Aircraft Structures for Engineering Students*, 4th ed. (2007), Chapters 16 to 18; Bruhn, *Analysis and Design of Flight Vehicle Structures* (1973), Chapter A15.

### Airfoil

The height of the upper and lower surface at a chord position, as fractions of the chord, is computed by `Airfoil.surface_heights`: by straight lines between the points of an outline the engineer gives, or from the NACA four-digit formula (Jacobs, Ward and Pinkerton, NACA Report 460, 1933). For digits $`m\,p\,tt`$, with $`m`$ in hundredths, $`p`$ in tenths and the thickness $`t`$ in hundredths of the chord:

```math
y_t = 5t\left(0.2969\sqrt{x} - 0.1260x - 0.3516x^2 + 0.2843x^3 - 0.1015x^4\right)
```

```math
y_c = \begin{cases} \dfrac{m}{p^2}\left(2px - x^2\right) & x < p \\[2mm] \dfrac{m}{(1-p)^2}\left(1 - 2p + 2px - x^2\right) & x \ge p \end{cases}
\qquad
x_{u,l} = x \mp y_t\sin\theta, \quad z_{u,l} = y_c \pm y_t\cos\theta, \quad \tan\theta = \frac{dy_c}{dx}
```

The thickness is laid off at right angles to the camber line, so the surface point above a chord position belongs to a camber point slightly beside it; that point is found by repeating $`x_p = x \pm y_t(x_p)\sin\theta(x_p)`$.

<!-- code: Airfoil.surface_heights -->

### Air density and dynamic pressure

The density ratio $`\sigma = \rho/\rho_0`$ of the International Standard Atmosphere up to 11 km (ISO 2533:1975) is computed by `density_ratio`, with $`T_0 = 288.15`$ K, $`p_0 = 101\,325`$ Pa, a lapse rate $`\lambda = 6.5`$ K/km, $`R = 287.05287`$ J/(kg K), $`g_0 = 9.80665`$ m/s² and $`\rho_0 = p_0/(RT_0) = 1.2250`$ kg/m³:

```math
\sigma(h) = \left(1 - \frac{\lambda h}{T_0}\right)^{\frac{g_0}{R\lambda} - 1}
```

<!-- code: density_ratio -->

The dynamic pressure is computed by `dynamic_pressure`. An equivalent airspeed is the speed that gives the same dynamic pressure at sea-level density, so it loads the wing alike at every altitude; a true airspeed does not:

```math
q = \tfrac{1}{2}\rho_0 V_e^2 = \tfrac{1}{2}\rho_0\,\sigma(h)\,V^2
```

<!-- code: dynamic_pressure -->

### Load cases

The set of cases, each at every altitude of the envelope, is computed by `flight_cases` (14 CFR Part 23 as it stood before Amendment 23-64: 23.333, 23.337, 23.341, 23.349). With $`n_p`$ and $`n_n`$ the positive and negative limit load factors:

| Cases | Condition | Speed | Load factor |
| --- | --- | --- | --- |
| 1 to 5 | Level flight | stall with flaps, stall without, cruise, dive, flutter | 1 |
| 6, 7 | Positive maneuver, high and low angle of attack | positive maneuver speed, dive | $`n_p`$ |
| 8, 9 | Negative maneuver, high and low angle of attack | negative maneuver speed, dive | $`n_n`$ |
| 10 to 13 | Gust up and down | cruise, dive | stated, or $`1 \pm \Delta n`$ below |
| 14, 15 | Roll, aileron down and up | cruise | 1 |
| 16, 17 | Roll in a pull-up, aileron down and up | positive maneuver speed | a stated fraction of $`n_p`$ |

A case whose speed, gust entry or aileron the envelope does not state is not run and is listed with what it needs; nothing is assumed in its place (ADR-0003).

<!-- code: flight_cases -->

The change of load factor in a gust, when the gust load factors are not stated, is computed by `gust_load_factor_increment` from the derived gust speed $`U_{de}`$, the equivalent airspeed $`V_e`$, the lift curve slope $`a`$ per radian, the wing loading $`W/S`$ and the mean chord $`\bar{c}`$ (14 CFR 23.341(c)):

```math
\Delta n = \frac{K_g\,\rho_0\,U_{de}\,V_e\,a}{2\,(W/S)}, \qquad K_g = \frac{0.88\,\mu_g}{5.3 + \mu_g}, \qquad \mu_g = \frac{2\,(W/S)}{\rho\,\bar{c}\,a\,g}
```

The regulation prints the first as $`K_g U_{de} V a / (498\,(W/S))`$ with $`V`$ in knots, $`U_{de}`$ in ft/s and $`W/S`$ in lb/ft²; 498 is $`2/\rho_0`$ in those units, rounded.

<!-- code: gust_load_factor_increment -->

### Loads along the span

Running lift, shear, bending moment and torque at the stations of every case are computed by `span_loads`. One side of the wing carries $`P = nW/2`$ over its half span $`L`$. Schrenk's approximation (NACA TM 948, 1940) takes the mean of a load in proportion to the chord, uniform here, and an elliptical load of the same total, with $`\eta = y/L`$:

```math
w(y) = \frac{1}{2}\left[\frac{4P}{\pi L}\sqrt{1 - \eta^2} + \frac{P}{L}\right]
```

The shear and the bending moment are its exact integrals from the station to the tip:

```math
V(y) = \frac{1}{2}\left[\frac{2P}{\pi}\left(\frac{\pi}{2} - \arcsin\eta - \eta\sqrt{1-\eta^2}\right) + P\,(1-\eta)\right]
```

```math
M(y) = \frac{1}{2}\left[\frac{2PL}{\pi}\left(\eta\arcsin\eta - \frac{\pi}{2}\eta + \sqrt{1-\eta^2} - \frac{(1-\eta^2)^{3/2}}{3}\right) + \frac{PL}{2}(1-\eta)^2\right]
```

At the root $`V = P`$ and $`M = PL\,(1/4 + 2/(3\pi))`$: the lift of one side acts at the mean of $`L/2`$ and $`4L/(3\pi)`$. An aileron between $`y_1`$ and $`y_2`$ adds $`\Delta w = q\,c\,\Delta c_l`$ over its span, with $`\hat{y}`$ the station moved into $`[y_1, y_2]`$:

```math
\Delta V = \Delta w\,(y_2 - \hat{y}), \qquad \Delta M = \frac{\Delta w}{2}\left[(y_2 - y)^2 - (\hat{y} - y)^2\right] \ \ (y < y_2)
```

The torque about the shear center, nose up positive, has the lift at the aerodynamic center $`x_{ac}`$ acting ahead of the shear center $`x_{sc}`$, the airfoil's own moment on every unit of span, and the aileron's change of it over the aileron's span:

```math
T(y) = (x_{sc} - x_{ac})\,V(y) + q\,c^2 c_m\,(L - y) + q\,c^2\,\Delta c_m\,(y_2 - \hat{y})
```

Roll acceleration, the change of angle of attack in a roll and the wing's elastic twist are not modeled, and the wing's own weight is not subtracted.

<!-- code: span_loads -->

### Section

A symmetric layup under in-plane load strains alike through its thickness, so each ply angle has one stress state. A wall's own spanwise curvature $`k_x`$, its other moments free, adds a strain that grows through the thickness: with $`\mathbf{d} = \mathbf{D}^{-1}`$ (the core between the halves, Section 12), a point at $`\zeta`$ from the wall's mid-surface strains by $`\zeta\,\mathbf{d}_{\cdot 1} k_x / d_{11}`$, largest at the outer face of each angle's outermost ply, $`\zeta_\theta`$, on either side. The membrane moduli of a layup of plies of thickness $`t`$ (Section 6, with $`\mathbf{a} = \mathbf{A}^{-1}`$) and the stress in each ply angle are computed by `member_laminate`:

```math
E_x = \frac{1}{t\,a_{11}}, \qquad G_{xy} = \frac{1}{t\,a_{66}}, \qquad
\boldsymbol{\sigma}_{12}^{\theta} = \mathbf{T}_\sigma(\theta)\,\bar{\mathbf{Q}}(\theta)\left(\mathbf{a}\begin{bmatrix}N_x & 0 & N_{xy}\end{bmatrix}^T \pm \zeta_\theta\,\frac{\mathbf{d}_{\cdot 1}}{d_{11}}\,k_x\right)
```

<!-- code: member_laminate -->

The box is the part of the section between the spars, drawn as the shell model draws it (ADR-0116): each skin is the airfoil's surface moved inward along its outward normal $`\mathbf{n}`$ by half the skin's whole thickness $`h`$, plies and core, and each web is a straight wall at its chord position from the lower skin's mid-surface to the upper's. The skins' mid-surface heights are computed by `mid_surface_heights`:

```math
\begin{bmatrix}x_m \\ z_m\end{bmatrix} = \begin{bmatrix}x \\ z\end{bmatrix} - \frac{h}{2}\,\mathbf{n}
```

<!-- code: mid_surface_heights -->

The walls are cut into straight pieces, 32 on each skin and 8 on each web, and worked as one closed thin-walled cell (Megson, *Aircraft Structures for Engineering Students*, 4th ed., 2007, Chapters 16 to 18); its properties are computed by `box_section`. Each wall carries load in proportion to its stiffness per unit length, $`E_x t`$ and $`G_{xy} t`$ of its plies. The centroid and the second moments are taken round the cell, $`x`$ along the chord and $`z`$ up, from the modulus-weighted centroid:

```math
\bar{x} = \frac{\oint E t\,x\,ds}{\oint E t\,ds}, \quad \bar{z} = \frac{\oint E t\,z\,ds}{\oint E t\,ds}, \qquad
EI_{zz} = \oint E t\,(z - \bar{z})^2 ds, \quad EI_{xx} = \oint E t\,(x - \bar{x})^2 ds, \quad EI_{xz} = \oint E t\,(x - \bar{x})(z - \bar{z})\,ds
```

The lift's moment $`M`$ acts with no chordwise moment, so a cambered box bends about an inclined axis. With $`r = EI_{xz}/EI_{xx}`$, its curvature and the strain of a point are:

```math
\kappa = \frac{M}{EI}, \quad EI = EI_{zz} - \frac{EI_{xz}^2}{EI_{xx}}, \qquad \varepsilon = -\kappa\left[(z - \bar{z}) - r\,(x - \bar{x})\right], \qquad N_x = E_x t\,\varepsilon, \quad k_x = -\kappa\,(n_z - r\,n_x)
```

The walls' axis $`s`$ runs round the cell forward along the upper skin, down the front web, aft along the lower skin and up the rear web; it is the second axis of each wall's laminate, whose first is the span and whose third is the outward normal. Spanwise equilibrium of a wall, $`\partial N_x/\partial y + \partial q/\partial s = 0`$ with $`dM/dy = -V`$, gives the shear flow of a vertical shear $`V`$ in the cell cut where the upper skin meets the rear web, and the constant flow $`q_0`$ that closes the cell with no twist, so that the shear acts at the shear center $`x_{sc}`$:

```math
q_b(s) = -\frac{V}{EI}\int_0^s E t\left[(z - \bar{z}) - r\,(x - \bar{x})\right]ds, \qquad q = q_b + q_0, \quad q_0 = -\frac{\oint q_b\,ds/(G t)}{\oint ds/(G t)}, \qquad V x_{sc} = -\oint q\,(z\,e_x - x\,e_z)\,ds
```

with $`\mathbf{e}`$ the direction of $`s`$. The flow is quadratic along a straight piece and is integrated exactly by Simpson's rule. Part of the shear is carried by the skins where they slope; each web's share is the vertical force of its own flow. A torque $`T`$ about the shear center, nose up, adds a constant flow round the cell of enclosed area $`A_c`$ (inside the mid-surfaces) and twists it by $`T/GJ`$ (Bredt-Batho):

```math
q_T = -\frac{T}{2A_c}, \qquad GJ = \frac{4A_c^2}{\oint \dfrac{ds}{G\,t}}
```

The walls' own bending about their mid-surface is left out of $`EI`$: for a sandwich skin it is about $`(c/2)^2/z^2`$ of the skin's part, $`c`$ the core and $`z`$ the skin's height, 2 % on the example wing, and leaving it out raises the strains by as much. Mass is that of the walls of one side, their lengths round the cell times the plies' and the core's mass per area; the skin ahead of the front spar and behind the rear spar is in neither the stiffness nor the mass, but for the outer halves of the spar caps of Section 15. The first bending frequency is that of a uniform cantilever of mass per length $`m'`$ (Blevins, *Formulas for Natural Frequency and Mode Shape*, 1979, Table 8-1), with $`\beta_1 = 1.8751`$ the first root of $`1 + \cos\beta\cosh\beta = 0`$:

```math
f_1 = \frac{\beta_1^2}{2\pi}\sqrt{\frac{EI}{m' L^4}}
```

<!-- code: box_section -->

Each skin buckles as a flat, simply supported plate as wide as its length $`b`$ round the curve between the spars, computed by `skin_buckling_load` and `long_plate_buckling_load`: without ribs as a long plate, the lowest value of the closed form of Section 8 over the length of a half-wave (Whitney Eq. 5.80); with ribs, by the closed form of Section 8 with the length of the rib bay the station lies in as the panel's length, at a rib the longer of its two bays (ADR-0150). The ribs are a list of stations, evenly spaced or each placed on its own, so the bays may differ along the span. $`D_{16}`$ and $`D_{26}`$ are dropped, which overstates the load of a skin with angle plies away from its mid-plane; the skin's curve, which raises the load, and the shear in the skin, which lowers it, are left out:

```math
N_{cr} = \frac{2\pi^2}{b^2}\left[\sqrt{D_{11}D_{22}} + D_{12} + 2D_{66}\right]
```

With a core whose shear modulus is given, the load is the same mode's with the core's shear (Section 8, "A soft core"), $`S`$ of the skin's plies and core computed by `core_shear_of`: with ribs from the closed form, without them the lowest over 241 half-wave lengths from 0.02 to 20 widths, and never above $`S`$ itself. A web's shear buckling below takes its core's in the same way. Without a core's shear modulus the softness is left out, and the answer says so (`not_checked`).

<!-- code: skin_buckling_load, long_plate_buckling_load -->

<!-- code: core_shear_of -->

The load set against it is the skin's mean compression across the chord. For an isotropic plate whose compression falls linearly across its width to $`\psi`$ times its largest, the buckling coefficient of the largest is $`k_\sigma = 8.2/(1.05 + \psi)`$ (EN 1993-1-5, Table 4.1), so the mean compression at buckling, $`k_\sigma (1 + \psi)/2`$, stays between 3.9 and 4.0 for $`\psi`$ from 0 to 1: the mean of a varying compression buckles a plate as a uniform compression of the same size does, within 2.5 %.

### Checks of every case

The checks of every case at every station are computed by `analyze_wing`, on arrays over cases and stations; a case whose loads repeat another's is checked once. At every point of every wall, the corners and 31 points between them on each skin and 7 on each web, a wall carries the $`N_x`$ and $`k_x`$ of the moment, and the shear flow $`q(s)`$ of the shear and $`q_T`$ of the torque, added with their signs:

```math
N_{xy} = q(s) + q_T
```

Every ply angle is checked at the outer face of its outermost ply on both sides of the wall. The strength ratio $`R`$ of the weakest follows Section 5 by the criterion the envelope names. A skin's buckling ratio is its $`N_{cr}`$ over its mean compression; each web's buckling ratio is its bay's buckling shear flow over the size of the web's mean shear flow. Deflection and twist are integrated along the span by the trapezoid rule:

```math
\delta(y) = \int_0^y\!\!\int_0^{s} \kappa\,dr\,ds, \qquad \phi(y) = \int_0^y \frac{T}{GJ}\,ds
```

A margin is the ratio over a factor on the limit load, less one, at the ultimate factor and, when the envelope gives one, at the proof factor:

```math
MS = \frac{R}{FS} - 1
```

<!-- code: analyze_wing -->

A web bay between two ribs (the whole span without ribs) buckles in shear as a plate simply supported on its four edges, the web's height $`h`$ wide and as long as the bay the station lies in, but never taken longer than $`5h`$, beyond which an isotropic plate's load is within 3 % of the infinitely long one's. Its buckling shear flow is the lower of the two directions of the shear, computed by `web_shear_buckling_load`:

```math
q_{cr} = \min_{\pm}\,\lambda\!\left(\mathbf{D}_{web},\ \min(s, 5h),\ h,\ (0, 0, \pm 1)\right)
```

with $`\lambda`$ the Ritz double sine series of Section 7 (`ritz_buckling`, 14 terms a direction). A web's $`+45`$ and $`-45`$ plies are not alike in bending ($`D_{16}, D_{26} \ne 0`$), so one direction of the shear buckles the bay sooner, by about two on a $`[45/-45/0]_s`$ web, and the beam does not follow the shear's sign. Two things move a real web's buckle from this one, in opposite directions: the skins hold its top and bottom edges harder than simple supports, which raises it, and its own bending stress, spanwise compression along one edge in a lift case, is left out, which lowers it. On the example wing's former $`[45/-45/0]_s`$ web this check put the root bay's buckle at 1.09 times limit load and a large-deflection solution of the finite element model at about 1.6 (ADR-0115 amendment 2).

<!-- code: web_shear_buckling_load -->

Checks: `engine/validation/wing_cases/constructed-straight-sandwich-wing.toml`, a wing with a straight-sided airfoil worked by hand in `engine/validation/closed_forms.py` without the engine, its box one closed cell of four flat walls whose shear flow is integrated wall by wall in closed form, every face of every ply checked along each wall; the section's own sums in `engine/tests/test_wing.py` (the shear flow carries the shear at the shear center and the torque round the box, the bending load sums to the moment and to no force, a rectangular box shares the shear equally between its webs); the ply check against `first_ply_failure` of the whole laminate and, for a sandwich, ply by ply with the core between the faces; the gust formula against the regulation's printed form; the web's buckling shear flow against Timoshenko and Gere's $`k_s = 5.35 + 4(b/a)^2`$ for an isotropic plate within 2 %, and on one $`[45/-45/0]_s`$ web against CalculiX's buckling of the same flat plate within 1.2 % in both directions (ADR-0117). The finite element model of the same description is compared case by case in ADR-0117 and ADR-0115 amendment 3: on the example wing the section's bending and torsion stiffness are within 2 % and 4 % of the shell model's, its shear center within 0.3 mm, and the lowest skin margin outboard of the root +0.154 against +0.146.

### Divergence and aileron reversal

The wing's static aeroelastic checks treat it as a uniform cantilever in torsion with strip-theory lift: lift acts at the aerodynamic center, a distance $`e`$ ahead of the shear center, with the section's lift slope $`a`$. The elastic twist $`\theta(y)`$, nose up, obeys

```math
GJ\,\theta'' + q\,c\,e\,a\,\theta = -m(y), \qquad \theta(0) = 0, \quad \theta'(L) = 0
```

where $`m`$ is the moment per unit span of every other load about the shear center. The dynamic pressure at which the wing diverges, the lowest at which the equation has a solution with no load, $`\lambda L = \pi/2`$ with $`\lambda^2 = q c e a / GJ`$, is computed by `divergence_dynamic_pressure`:

```math
q_D = \left(\frac{\pi}{2L}\right)^2 \frac{GJ}{c\,e\,a}
```

A wing whose aerodynamic center is not ahead of its shear center ($`e \le 0`$) does not diverge. An aileron over $`[y_1, y_2]`$ adds $`q c\,\Delta c_l`$ of lift per unit span at the aerodynamic center and $`q c^2 \Delta c_m`$ of moment about it. The lift it adds to the flexible wing is computed by `aileron_lift`:

```math
\frac{\Delta L}{q c} = \Delta c_l\,(y_2 - y_1) - \frac{a\,q\,c\,(e\,\Delta c_l + c\,\Delta c_m)}{GJ}\int_{y_1}^{y_2}\psi\,dy
```

with $`\psi'' + \lambda^2\psi = 1`$, $`\psi(0) = 0`$, $`\psi'(L) = 0`$ the twist under a unit moment per unit span; by reciprocity of the torsion equation, the lift lost to the twist of a moment over $`[y_1, y_2]`$ is its integral there, computed by `twist_influence`:

```math
\int_{y_1}^{y_2}\psi\,dy = \frac{1}{\lambda^2}\left[y_2 - y_1 + g(y_2) - g(y_1)\right], \qquad g(y) = \frac{\sin\lambda(L - y)}{\lambda\cos\lambda L}
```

with $`\sin`$ and $`\cos`$ becoming $`\sinh`$ and $`\cosh`$ when $`\lambda^2 < 0`$, and a two-term series in $`\lambda^2`$ when $`|\lambda^2| L^2 < 10^{-6}`$. The reversal dynamic pressure, the lowest at which the aileron adds no lift, is computed by `reversal_dynamic_pressure`; it depends only on the ratio $`\Delta c_l / \Delta c_m`$, and does not occur below divergence when $`e\,\Delta c_l + c\,\Delta c_m`$ has the sign of $`\Delta c_l`$. Both are reported as equivalent airspeeds, $`V = \sqrt{2q/\rho_0}`$, beside the envelope's dive speed. Bisplinghoff, Ashley and Halfman, Aeroelasticity (1955), chapter 8; Hodges and Pierce, Introduction to Structural Dynamics and Aeroelasticity, 2nd ed. (2011), chapter 5. Not modeled: sweep, taper, the lift's drop toward the tip, and compressibility; flutter follows.

<!-- code: divergence_dynamic_pressure -->
<!-- code: aileron_lift -->
<!-- code: twist_influence -->
<!-- code: reversal_dynamic_pressure -->

Checks: `engine/tests/test_wing_aeroelastic.py` solves the same torsion equation by finite differences, written without these formulas: its lowest eigenvalue against $`q_D`$, its twist integral against `twist_influence` for $`\lambda^2`$ of both signs and near zero, and its aileron lift against `aileron_lift`, changing sign at the reversal dynamic pressure.

### Flutter estimate

Flutter is estimated on the typical section: one strip of the wing that plunges ($`h`$, down positive) and pitches ($`\theta`$, nose up) about its elastic axis, $`a\,b`$ aft of mid-chord with $`b`$ the semichord. Its mass per unit span $`m`$ has its center $`x_\theta b`$ aft of the axis and radius of gyration $`r b`$ about it; its springs are set by the wing's first bending and first torsion frequencies $`\omega_h`$ and $`\omega_\theta`$:

```math
m\ddot h + m b x_\theta \ddot\theta + k_h h = -L, \qquad m b x_\theta \ddot h + m b^2 r^2 \ddot\theta + k_\theta \theta = M
```

For harmonic motion at the reduced frequency $`k = \omega b / U`$, Theodorsen's lift and moment about the elastic axis, divided by $`\pi\rho b^3\omega^2`$ and $`\pi\rho b^4\omega^2`$ per unit $`h/b`$ and per unit $`\theta`$, are computed by `airload`:

```math
\begin{aligned}
\hat L_h &= -1 + \tfrac{2iC}{k}, & \hat L_\theta &= a + \tfrac{i}{k} + \tfrac{2C}{k^2} + \tfrac{iC(1 - 2a)}{k},\\
\hat M_h &= -a + \tfrac{2i(a + \frac12)C}{k}, & \hat M_\theta &= \tfrac18 + a^2 - \tfrac{i(\frac12 - a)}{k} + \tfrac{2(a + \frac12)C}{k^2} + \tfrac{i(a + \frac12)(1 - 2a)C}{k}
\end{aligned}
```

with Theodorsen's function $`C(k)`$ by R. T. Jones's approximation, computed by `theodorsen`, within 0.02 of the exact function:

```math
C(k) \approx 1 - \frac{0.165}{1 - 0.0455\,i/k} - \frac{0.335}{1 - 0.3\,i/k}
```

The k method gives both springs a structural damping, $`k(1 + ig)`$, and for each reduced frequency solves for $`Z = (\omega_\theta/\omega)^2(1 + ig)`$, with $`\mu = m/(\pi\rho b^2)`$ and $`\sigma = \omega_h/\omega_\theta`$:

```math
\begin{bmatrix} 1 - \hat L_h/\mu & x_\theta - \hat L_\theta/\mu \\ x_\theta + \hat M_h/\mu & r^2 + \hat M_\theta/\mu \end{bmatrix}
\begin{bmatrix} h/b \\ \theta \end{bmatrix} = Z \begin{bmatrix} \sigma^2 & 0 \\ 0 & r^2 \end{bmatrix} \begin{bmatrix} h/b \\ \theta \end{bmatrix}
```

Each root gives $`\omega = \omega_\theta/\sqrt{\operatorname{Re} Z}`$, the speed $`U = \omega b/k`$ and the damping $`g = \operatorname{Im} Z/\operatorname{Re} Z`$ the strip would need to hold that motion; the sweep runs $`k`$ from 4 down to 0.01, follows each root from one $`k`$ to the next, and the flutter speed, computed by `flutter_speed`, is the lowest at which a root's $`g`$ rises through zero. It is a true airspeed at the density given; the finite element model reads it at each altitude of the envelope as the envelope's kind of airspeed. Theodorsen, NACA Report 496 (1935); R. T. Jones, NACA Report 681 (1940); Bisplinghoff, Ashley and Halfman (1955), chapters 5 and 9; Hodges and Pierce (2011), chapter 5. An estimate only: two-dimensional air on one strip, the first bending and torsion modes alone, no compressibility, sweep or control surface, and only the mass the description holds.

<!-- code: theodorsen, airload, flutter_speed -->

Checks: `engine/tests/test_wing_flutter.py`: $`C(k)`$ at its limits and against the exact function at three reduced frequencies; the strip $`a = -1/5`$, $`x_\theta = 1/10`$, $`r^2 = 6/25`$, $`\sigma = 2/5`$, $`\mu = 20`$ flutters at $`U/(b\omega_\theta) = 2.170`$; mass moved forward, a heavier strip and thinner air each raise the speed. `fea/tests/test_wing_model.py` solves the same strip by the p-k method with the exact $`C(k)`$ from the Hankel functions, written without this module: 2.184, within 1 %.

## 14. Design rules of a stack (`layup_rules.py`)

Four rules a designer checks on a stack before any load (ADR-0123). They are rules of practice, not physics: a rule not met is a warning, nothing else in the engine reads the result, and no number of an analysis changes with it. Plies are counted, not weighed by thickness, as the rules are stated, and a fiber at $`\theta`$ is the fiber at $`\theta + 180°`$, so $`135°`$ counts as $`-45°`$ and $`-90°`$ as $`90°`$. The limits are the designer's: the least share $`s_{\min}`$ (default 10 %, at most 25 %, since four directions cannot each hold more) and the most plies of one angle in a row $`r_{\max}`$ (default 4).

The 10 % rule asks that the laminate be carried by its fibers in every direction (MIL-HDBK-17-3F, Volume 3, Section 5.6.5.2.1, p. 5-69). With $`n`$ plies and $`n_d`$ of them in direction $`d`$, it is met when

```math
\frac{n_d}{n} \ge s_{\min} \qquad \text{for each } d \in \{0°, +45°, -45°, 90°\},
```

a ply at any other angle counting only in $`n`$. It is checked by `ten_percent_rule`.

<!-- code: ten_percent_rule -->

Plies of one angle next to each other act as one thick ply, which cracks between plies more readily; the run counts across the middle of a solid laminate, where the two middle plies touch, but not across a core. The longest run, its angle and its first and last ply are computed by `in_a_row_rule`, and the rule is met when that run is at most $`r_{\max}`$. The default of four is the handbook's for tape (MIL-HDBK-17-3F, Volume 3, Section 5.6.5.2.1, p. 5-69); thicker plies call for a smaller $`r_{\max}`$.

<!-- code: in_a_row_rule -->

Balance and symmetry are the stack's own facts of section 10 (`is_balanced`, `is_symmetric`): a balanced stack has $`A_{16} = A_{26} = 0`$, so stretching does not shear it, and a symmetric one has $`\mathbf{B} = 0`$, so stretching does not bend it. Their words, the plies at each off-axis angle without a partner and the first ply that does not mirror its own, are checked by `balance_rule` and `symmetry_rule`; a core must also sit in the middle, with as many plies on each side.

<!-- code: balance_rule, symmetry_rule -->

All four on one stack, listed from one face to the other with the core after a given ply, are checked by `layup_rules`. A wing judges its skins, spar webs and ribs this way, both halves of each with the core between them, by the limits of its file's `[design_rules]`; the wing's report lists every rule of every layup with one plain sentence and the numbers behind it.

<!-- code: layup_rules -->

Checks: `engine/tests/test_layup_rules.py`: stacks counted by hand, among them $`[0/\pm 45/90]_s`$ meeting every rule, one $`90°`$ ply in twelve (8.3 %) short of 10 % and one in ten meeting it, $`[\pm 45/0_2]_s`$ with four $`0°`$ plies across the middle, the same run broken by a core, unpaired $`+45°`$ plies, partners of another thickness, and a core off the middle; the example wing's limits changed with every analysis number the same.

## 15. Spar caps and layups that change along the span (`wing/`)

A spar cap is a strip of each skin centred on each web with a solid layup of its own, usually more plies at $`0°`$ to carry the bending (ADR-0125). Its width along the chord is the same from root to tip. Any layup, a skin, a spar web or the spar caps, may also change along the span: each zone is a stretch of the half span, from a start to an end as fractions of it, with a half stack of its own, and outside its zones the part keeps its own half stack. A rib stands at one station and has no zones. The wing is cut into stretches of constant layup wherever any part's stack changes, and each stretch has its own section, worked as in Section 13.

In a section with caps, each stretch of a skin, a cap, the panel between the caps and the other cap, lies at its own mid-surface: the airfoil's surface moved inward by half its own thickness, so a solid cap beside a cored skin lies nearer the surface. The webs run between the caps' mid-surfaces. Where a cap's mid-surface and the skin's differ, a straight step joins them, as the skin's faces close onto the cap: the shear flow goes on through it, with the skin's $`G t`$ in $`\oint ds/(G t)`$ and its line in the outline of $`A_c`$, and it carries no spanwise load, $`E t = 0`$ in the centroid and $`EI`$. The half of each cap outside the box is an open flange. It adds to the centroid and to $`EI`$, and its shear flow is nothing at its free edge and gathers along it to the corner where it meets the cell, where the whole of it joins the cell's open flow:

```math
q_f(s) = -\frac{V}{EI}\int_{\text{free edge}}^{s} E t\left[(z - \bar{z}) - r\,(x - \bar{x})\right]ds, \qquad q_b(\text{corner}^+) = q_b(\text{corner}^-) + q_f(\text{corner})
```

The cell's open flow then comes back to nothing at the cut, since the first moment of the whole section about its centroid is nothing. The flanges are open, so the closing flow $`q_0`$ and the torque's flow $`q_T`$ run round the cell only. Every point of every stretch of wall, the flanges included, is checked ply by ply as in Section 13; a step's plies are its neighbours', checked there. The skin panel that buckles is the skin between the caps' inner edges, $`b`$ its length round the curve. The mass counts each cap's whole width, both halves, while the skin outside the box is counted nowhere, so a wing with caps reads heavier than it is by the skin their outer halves replace.

The stations along the span are the equally spaced ones and every change twice, once with the section inboard of it and once with the one outboard, computed by `stations_of`. The loads of Section 13 do not depend on the section, except the torque, which each station takes about its own shear center (the stretches' shear centers differ by under a millimetre on the example). The curvature $`M/EI`$ and the rate of twist $`T/GJ`$ jump at a change, and the trapezoid rule over the two stations at one $`y`$ adds nothing, so the deflection and twist integrals of Section 13 take the jump as it is.

The first bending frequency of a wing whose section changes is that of a clamped-free beam of about 200 cubic (Hermite) elements with an edge at every change, each with its stretch's $`EI`$ and mass per length $`m'`$, the consistent mass matrix (Przemieniecki, *Theory of Matrix Structural Analysis*, 1968, Sections 5.3 and 11.3), solved as $`\mathbf{K}\mathbf{v} = \omega^2\mathbf{M}\mathbf{v}`$ for its lowest $`\omega`$; it is computed by `bending_frequency`. For an element of length $`h`$:

```math
\mathbf{k} = \frac{EI}{h^3}\begin{bmatrix}12 & 6h & -12 & 6h\\ 6h & 4h^2 & -6h & 2h^2\\ -12 & -6h & 12 & -6h\\ 6h & 2h^2 & -6h & 4h^2\end{bmatrix}, \qquad
\mathbf{m} = \frac{m' h}{420}\begin{bmatrix}156 & 22h & 54 & -13h\\ 22h & 4h^2 & 13h & -3h^2\\ 54 & 13h & 156 & -22h\\ -13h & -3h^2 & -22h & 4h^2\end{bmatrix}
```

A uniform wing keeps the closed form of Section 13, and the beam of a uniform wing cut at any station gives it again within $`2\times10^{-6}`$, the round-off of the eigenvalue. Divergence and reversal of Section 13 are worked with each stretch's section taken as the whole wing's, and the lowest dynamic pressure of each is kept, computed by `lowest_aeroelastic`. It is a simple estimate: on the safe side when one stretch is both the weaker in torsion and the one with the longer arm, and not a bound when those are different stretches.

<!-- code: stations_of, bending_frequency, lowest_aeroelastic -->

Where a stack changes, plies end: a ply drop. Three rules of practice judge it, warnings like those of Section 14, checked by `ply_drop_rules` on the two half stacks either side, listed from the outside. $`n_d`$ plies end, both halves counted, $`2\,(n_{\text{thick}} - n_{\text{thin}})`$ for half stacks of $`n_{\text{thick}}`$ and $`n_{\text{thin}}`$ plies; at most $`d_{\max}`$ should end at one place (default 2). The thickness tapers over a run-out, the drop ratio $`\rho`$ times the thickness that ends (default 20 to 1), which must fit in the thicker side's stretch of length $`L_{\text{thick}}`$, with $`t_p`$ the ply thickness:

```math
n_d \le d_{\max}, \qquad \rho\, n_d\, t_p \le L_{\text{thick}}
```

The plies that end are found by matching the thinner stack to the thicker one ply by ply from the outside, each ply of the thinner taken at the first ply of the thicker of the same angle; a stack that cannot be matched this way changes angle or order, not only ends, and is not a ply drop. The outside ply should run on over the ends of the others, so that no ply's edge is on the surface. A wing judges every change of its skins, spar webs and spar caps this way, by the limits of its file's `[design_rules]`, and lists the rules of every stretch of every part as in Section 14.

<!-- code: ply_drop_rules -->

Checks: `engine/tests/test_wing_caps.py`: a flat-sided box with caps summed by hand strip by strip (its $`EI`$, $`GJ`$ by Bredt-Batho with the steps in the loop, its enclosed area and its mass, each within $`10^{-12}`$); on NACA 2412 and 0012 boxes with caps, the shear flow with the steps put back carries a unit shear at the shear center and is nothing at every flange's free edge, and the bending load sums to the moment and to no force; zones in order, merged where alike, and the span cut where any part changes; the stations doubled at a change; the beam against the closed form; the same wing in US units. `engine/tests/test_layup_rules.py`: ply drops counted by hand, the run-out on whichever side is thicker, the outside ply ending, and a change of angle that is not a drop.

## 16. Stepped lap bond (`repair/step_lap.py`)

How a bonded patch takes up the load of the laminate it covers, worked along one line (ADR-0130). Two adherends are bonded along a lap made of steps: the outer one (the patch) starts at its tip carrying nothing, and the inner one (the parent laminate) ends at the last step, at the cut or the hole, where the outer one carries the whole load $`T`$ per unit width. In a step each adherend has one thickness and one modulus along the load, and its stiffness is $`S = E t`$. The adherends only stretch and the adhesive only shears, with a shear strain uniform through its thickness $`\eta`$: a shear-lag model, Volkersen's (1938), as Hart-Smith applied it to stepped laps (NASA CR-112237, 1973). $`x`$ runs along the lap, and $`N`$ is the outer adherend's force per unit width.

The adhesive's shear stress is what changes the outer adherend's force, and its shear strain is the difference of the two displacements over $`\eta`$:

```math
\tau = \frac{dN}{dx}, \qquad \tau = \frac{G}{\eta}\,(u_o - u_i), \qquad \frac{du_o}{dx} = \frac{N}{S_o}, \qquad \frac{du_i}{dx} = \frac{T - N}{S_i}
```

Differentiating the second with the last two gives one equation for $`N`$ in a step, with the constants computed by `step_constants`:

```math
\frac{d^2N}{dx^2} = \lambda^2\,(N - P), \qquad \lambda^2 = \frac{G}{\eta}\left(\frac{1}{S_o} + \frac{1}{S_i}\right), \qquad P = T\,\frac{S_o}{S_o + S_i}
```

$`P`$ is the force the outer adherend carries where both strain alike, and $`1/\lambda`$ is the length over which the adhesive hands load across: a step much longer than a few $`1/\lambda`$ has a middle that carries no shear. The answer to a bonded joint states it for each step as the transfer length, beside the step's average shear stress $`(N_b - N_a) / 2c`$, the load the step hands over divided by its length.

A bond said to be long, with no length given, is worked at a length that leaves its two ends apart: $`(12 + 2\sqrt{2\gamma_p / \gamma_e})/\lambda`$, with $`\gamma_e`$ the adhesive's elastic shear strain and $`\gamma_p`$ its plastic one, 0 for a brittle one, rounded up. A bond twice as long has the same limits to one part in 100,000 (ADR-0184 amendment 42).

A step may have a layer under its adhesive that shears with it, in series (a pocket's resin, ADR-0199, of thickness $`t_r`$ and shear modulus $`G_r`$). The same shear stress passes through both and their slips add, so $`\tau = (u_o - u_i) / (\eta/G + t_r/G_r)`$, and $`G/\eta`$ above becomes $`1/(\eta/G + t_r/G_r)`$: a layer in series is a thicker bondline of the same adhesive. The layer's own stretching along the load is carried by neither adherend.

<!-- code: step_constants -->

With $`x`$ from the middle of a step of length $`2c`$, and $`N_a`$, $`N_b`$ the force at its start and its end, the solution and its slope are

```math
N(x) = P + \left(\frac{N_a + N_b}{2} - P\right)\frac{\cosh\lambda x}{\cosh\lambda c} + \frac{N_b - N_a}{2}\,\frac{\sinh\lambda x}{\sinh\lambda c}, \qquad
\tau(x) = \lambda\left[\left(\frac{N_a + N_b}{2} - P\right)\frac{\sinh\lambda x}{\cosh\lambda c} + \frac{N_b - N_a}{2}\,\frac{\cosh\lambda x}{\sinh\lambda c}\right]
```

They are the methods `outer_force` and `shear` of `StepLap`. For one step, $`N_a = 0`$ and $`N_b = T`$, this is Volkersen's solution for unlike adherends. Because $`\tau'' = \lambda^2\tau`$, the shear stress has no largest value in size inside a step: the peak is at an end of a step.

Both displacements are continuous from one step to the next, so the shear stress is too. Writing $`\tau`$ at the end of step $`k`$ and at the start of step $`k+1`$ with $`\alpha = \tfrac{\lambda}{2}\tanh\lambda c`$ and $`\beta = \tfrac{\lambda}{2}\coth\lambda c`$ gives one equation for each boundary between steps, three unknown forces in each, computed by `boundary_forces`; the lap under its load, solved, is computed by `step_lap`:

```math
(\alpha_k - \beta_k)\,N_{k-1} + (\alpha_k + \beta_k + \alpha_{k+1} + \beta_{k+1})\,N_k + (\alpha_{k+1} - \beta_{k+1})\,N_{k+1} = 2\alpha_k P_k + 2\alpha_{k+1} P_{k+1}, \qquad N_0 = 0, \quad N_m = T
```

These equations, their matrix and right side with the known end force moved to the right, are computed by `boundary_equations`; an answer gives each row with its numbers. Where every step is long, $`\lambda c > 3`$ and more, $`\tanh`$ and $`\coth`$ are both within half a percent of 1, so $`\alpha = \beta = \lambda/2`$, the terms beside the diagonal vanish and each load stands alone:

```math
N_k \to \frac{\lambda_k P_k + \lambda_{k+1} P_{k+1}}{\lambda_k + \lambda_{k+1}}
```

For a joint stated in letters the same rows are written by `stepped_formula` (`joint_formula_steps.py`, ADR-0238) in the statement's letters, for a lap or a doubler of 2 to 20 steps.

<!-- code: boundary_forces, boundary_equations, step_lap -->

A lap may instead end at a plane of symmetry that both adherends cross, as under the middle of a patch over a cavity that does not go through every ply (Section 17). The two halves pull alike, so nothing slips there and the shear stress is zero. The outer adherend's force at the end, $`N_m`$, is then one more unknown, and its equation is the shear stress at the end of the last step set to zero:

```math
(\alpha_m - \beta_m)\,N_{m-1} + (\alpha_m + \beta_m)\,N_m = 2\alpha_m P_m
```

For one step of length $`L`$ this gives $`N(L) = P\,(1 - 1/\cosh\lambda L)`$ and $`\tau(0) = P\,\lambda\tanh\lambda L`$: the outer adherend never takes more than its share $`P`$, and takes all of it only when the step is long.

A doubler is bonded to an adherend that is not cut: the inner adherend runs on past both ends of the bond, and the outer one, the doubler, ends at both (ADR-0130 amendment 8). Such a bond is computed by `with_doubler`. The equation is the same, and only the force at the far end changes: the doubler's tip is free there too, and the inner adherend carries the whole load at each end,

```math
N_0 = 0, \qquad N_m = 0
```

The bond passes load into the doubler over one end and back out of it over the other, with the shear stress opposite in sense at the two. For one step of length $`L`$

```math
N(x) = P\left(1 - \frac{\cosh\lambda x}{\cosh(\lambda L / 2)}\right), \qquad \tau(\pm L/2) = \mp P\,\lambda\tanh\frac{\lambda L}{2}
```

so the doubler takes at most its share $`P = T S_o / (S_o + S_i)`$, in its middle, and all of that only when it is long. That largest force, the load the bond passes, is computed by `taken_load` (`repair/plate_failure.py`). It is the half of a bond that ends at a plane of symmetry, stated whole, with steps that need not be alike on the two sides. The elastic limit, the yielding lap, a temperature change and the loads that break an adherend below hold with $`N_m = 0`$ in place of $`N_m = T`$.

<!-- code: with_doubler, taken_load -->

The solution for one step written in letters, for a joint stated with no values, is computed by `joint_formula` (`joint_formula.py`, ADR-0184 amendment 38). It writes the solution above with the end forces put in: $`N_a = 0, N_b = T`$ for a lap and $`N_a = N_b = 0`$ for a doubler. With $`N_a = 0`$ the lap's stress at the end the load comes in at and at the other is

```math
\tau = \lambda\left[\frac{T}{2}\coth\lambda c \pm \left(P - \frac{T}{2}\right)\tanh\lambda c\right]
```

so the larger is where the load comes in when $`S_o > S_i`$, and both are $`\tfrac{T\lambda}{2}\coth\lambda c`$ for like adherends. A third case is written only in letters: the anchor, whose inner adherend is pulled with $`F`$ and whose outer one is held at the same end of the bond, both free at the other. No load crosses the joint, so $`T = 0`$, $`P = 0`$ and, pulled at $`x = -c`$,

```math
N_o(x) = -N_i(x) = -F\,\frac{\sinh\lambda(c - x)}{\sinh 2\lambda c}, \qquad \tau(x) = F\lambda\,\frac{\cosh\lambda(c - x)}{\sinh 2\lambda c}, \qquad \tau_{\max} = F\lambda\coth 2\lambda c
```

at the end it is pulled and held at. With a change of temperature $`\Delta T`$, $`P`$ gains $`(\alpha_i - \alpha_o)\,\Delta T\,S_o S_i/(S_o + S_i)`$, as in the solver.

<!-- code: joint_formula -->

The model is linear, so the load at which the largest shear stress reaches the adhesive's shear strength $`\tau_p`$ is the applied load scaled, computed by `elastic_limit_load`. For a ductile adhesive this is where yielding starts, not failure. The load it gives does not depend on the load it is scaled from, so a joint or a repair stated with no load has one too, scaled from a unit load. The largest stress of an adherend in a step is its largest force over its thickness, the force taken at the step's ends and where $`\tau = 0`$ inside it.

```math
T_e = |T|\,\frac{\tau_p}{\max|\tau|}
```

<!-- code: elastic_limit_load -->

An adhesive that yields carries more. For one bondline between two uniform adherends $`a`$ and $`b`$, with a shear stress that rises to $`\tau_p`$ at the strain $`\gamma_e = \tau_p/G`$ and stays there until the strain $`\gamma_e + \gamma_p`$, multiplying the equation for the shear strain by its slope and integrating from deep inside a long overlap, where the strain dies away, to an end gives the load that end can take; the weaker end governs (Hart-Smith, NASA CR-112235, 1973). It is computed by `long_overlap_strength`:

```math
T_{\max} = \min_{\text{ends}}\sqrt{2\,\eta\,\tau_p\left(\tfrac{1}{2}\gamma_e + \gamma_p\right) S_a\left(1 + \frac{S_a}{S_b}\right)}
```

where $`a`$ is the adherend that carries the whole load at that end. The strength does not grow with the overlap's length: it is set by the adhesive's strain energy to failure and the adherends' stiffness. A double lap has two bondlines, each between half the inner adherend and one outer adherend, and its strength is computed by `double_lap_strength`; with the inner adherend as stiff as the two outer ones together it is $`4\sqrt{\eta\,\tau_p(\gamma_e/2 + \gamma_p)\,E_o t_o}`$. With $`\gamma_p = 0`$ the formula is the elastic limit of a long step.

<!-- code: long_overlap_strength, double_lap_strength -->

That formula is for a long overlap of one step. A lap of any length and any steps past its adhesive's yield is computed by `failure_lap` and `yielding_lap` (`repair/yielding_lap.py`, ADR-0130 amendment 2). The adhesive's shear strain $`\gamma`$ is the unknown, since past the yield the stress no longer tells it. In a step, with $`t(\gamma)`$ the stress the adhesive holds,

```math
\eta\,\frac{d\gamma}{dx} = \frac{N}{S_o} - \frac{T - N}{S_i}, \qquad \frac{dN}{dx} = t(\gamma), \qquad \frac{d^2\gamma}{dx^2} = \lambda^2\,\frac{t(\gamma)}{G}, \qquad
t(\gamma) = \begin{cases} G\gamma & |\gamma| \le \gamma_e \\ \pm\tau_p & \gamma_e < |\gamma| \le \gamma_e + \gamma_p \end{cases}
```

Where the adhesive is elastic the strain is the sum of $`\cosh`$ and $`\sinh`$ above; where it has yielded it is a parabola, $`\gamma'' = \pm\lambda^2\gamma_e`$. The strain's second derivative has the strain's own sign, so its size is largest at the ends of a step, and a step yields from its ends inward: at most a yielded length $`p`$ at its start, an elastic middle $`e`$ and a yielded length $`q`$ at its end, or it has yielded all along. With the strains at the step's ends $`\gamma_a`$ and $`\gamma_b`$ given, and $`m`$ and $`n`$ the slopes $`\gamma'/(\lambda\gamma_e)`$ at the two ends of the elastic middle, the three lengths are the one root of

```math
p + e + q = L, \qquad \lambda p = m + \sqrt{m^2 + 2\left(\frac{\gamma_a}{\gamma_e} - 1\right)}, \qquad \lambda q = -n + \sqrt{n^2 + 2\left(\frac{\gamma_b}{\gamma_e} - 1\right)}
```

for strains past the yield in the positive sense ($`p`$ or $`q`$ is zero at an end that is still elastic). The outer adherend's force is then $`N = P + (\tau_p/\lambda)\,\gamma'/(\lambda\gamma_e)`$ at every point of the step, and the lap is fixed by one equation at each step boundary, the force at the end of one step equal to that at the start of the next, with $`N_0 = 0`$ and $`N_m = T`$: as many equations as there are boundaries, for the strains there and the load, solved by Newton's method with the slopes written out.

The largest strain is held and the load found, not the other way round, because the load of a short lap stops rising while its strain goes on. `failure_lap` raises the largest strain from $`\gamma_e`$, where the lap is elastic, to $`\gamma_e + \gamma_p`$, where the adhesive parts: the load there is the one the adhesive fails at. `yielding_lap` finds the state under a given load: the elastic answer up to the elastic limit, past it the largest strain that gives the load, and none above the load the adhesive fails at. Each gives the lengths that have yielded and the strain and the stress anywhere. For a long uniform overlap the failure load is $`T_{\max}`$ above; for one step between adherends of one stiffness it is $`\tau_p\,(2p + (2/\lambda)\tanh(\lambda e/2))`$; and a lap short enough to yield all along carries $`\tau_p L`$ and no more. It is the failure of the adhesive in shear, not of the joint: peel, or an adherend, may break first. The states are those of a load that only rises.

A load may be asked for at a shear strain between the two, such as an allowable of $`\gamma_e + \tfrac14\gamma_p`$. The lap there is computed by `strained_lap`, which raises the largest strain to it in the same way (ADR-0238); at or below $`\gamma_e`$ it is that share of the elastic limit load. For one step the load of a long overlap at that strain is $`T_{\max}`$ with the plastic strain asked for in place of $`\gamma_p`$, the most a longer bond could add.

Several joints set side by side are each worked by all of this on their own by `joint_cases` (`joint_cases.py`, ADR-0238).

<!-- code: failure_lap, yielding_lap, strained_lap -->

A lap may also be sheared in its plane, by a shear load per unit width $`T_{xy}`$ along the bond's own length, alone or with $`T`$; the lap under both is computed by `combined_lap` (`repair/combined_lap.py`, ADR-0130 amendment 3). Each adherend then shears in its plane, and the slip between the two is along the bond's length, so the equations are the ones above with each adherend's in-plane shear modulus $`G_{xy}`$ in place of $`E`$ (Kim and Kedward, DOT/FAA/AR-01/7, 2001):

```math
\frac{d^2\tau_{xz}}{dx^2} = \lambda^2\,\tau_{xz}, \quad \lambda^2 = \frac{G}{\eta}\left(\frac{1}{E_o t_o} + \frac{1}{E_i t_i}\right), \qquad
\frac{d^2\tau_{yz}}{dx^2} = \lambda_s^2\,\tau_{yz}, \quad \lambda_s^2 = \frac{G}{\eta}\left(\frac{1}{G_o t_o} + \frac{1}{G_i t_i}\right)
```

The two stresses act at right angles in the bond's plane, each from its own load alone, and an adhesive that yields by von Mises' rule, with its shear strength $`\tau_p`$ the yield in pure shear, reaches its elastic limit where

```math
\sqrt{\tau_{xz}^2 + \tau_{yz}^2} = \tau_p, \qquad \text{that is} \qquad \left(\frac{T}{T_j}\right)^2 + \left(\frac{T_{xy}}{S_j}\right)^2 = 1
```

at a step boundary $`j`$, $`T_j`$ and $`S_j`$ being the two loads that alone bring the adhesive there to its strength. Within a step the square of each stress curves upward, so the sum is largest at a step's end and only the boundaries are asked. The lap stays elastic for the pairs of loads inside every boundary's ellipse; which one is reached first changes with the mix, so the end that yields first under one load need not be the one under both. `CombinedLap.factor` raises both loads together, and `limit_beside` one of them with the other held. The load past the elastic limit is worked under either load alone, not under both at once.

<!-- code: combined_lap -->

Adherends of composite are soft in shear through their thickness, and that spreads the load over more of the bond. Where the stress along an adherend is even through its thickness, equilibrium makes its shear stress fall evenly from $`\tau`$ at the bond to nothing at its far face, and its mean displacement, which its force stretches, lags its bonded face by $`\tau t / (3 G_t)`$, $`G_t`$ its transverse shear modulus. A third of each thickness then shears in series with the adhesive (MIL-HDBK-17-3F, Volume 3, Section 6.2.3.4.4; ADR-0130 amendment 4):

```math
\lambda^2 = \frac{1}{\eta/G + s\,(t_o/G_{t,o} + t_i/G_{t,i})}\left(\frac{1}{E_o t_o} + \frac{1}{E_i t_i}\right), \qquad s = \tfrac{1}{3}
```

The steps with this $`\lambda`$ are computed by `with_adherend_shear`, and everything above holds with them. Some texts take a quarter, so the share $`s`$ may be stated. From one step to the next the adhesive's strain runs on. Past the adhesive's yield the stress holds, the adherends' part of the slip holds with it and only the adhesive's strain grows: with $`r = s\,(t_o/G_{t,o} + t_i/G_{t,i})\,G/\eta`$, a step is solved in $`(|\gamma|/\gamma_e + r)/(1 + r)`$ in place of $`|\gamma|/\gamma_e`$.

The correction holds away from the bond's ends. Within about one adherend's thickness of an end the shear stress in the adherend has no room to spread evenly, and the bond carries more than the correction says. Against a solution in two dimensions that keeps the stretch along the load and the shear through the thickness, for adherends 2 mm thick with $`E/G_t = 15`$, the correction is within 16 % from one thickness in, and the largest stress, at the end itself, is 1.7 times what it gives for a bond of 0.1 mm, 1.3 times for one of 0.3 mm and 1.1 times for one of 1 mm. It stays below what the lap without the correction gives. So the two answers bound the largest stress, and the load at the elastic limit lies between their two: the one without the adherends' shear is the lower.

In a bond long beside $`1/\lambda`$ the largest stress is $`T\lambda`$ times a share the two stiffnesses set, so what that shear does to it is the ratio of the two $`\lambda`$, in which the load, the length and the moduli along the load do not stand. For a joint whose moduli, length or load are not stated the ratio is computed by `adherend_shear_effect` (`joint_formula.py`, ADR-0184 amendment 41), with $`t_{o,i}`$ half the thickness of an adherend that has a bond on each face:

```math
\frac{\tau_{\max}}{\tau_{\max,\,s=0}} = \left(1 + s\,\frac{G}{\eta}\left(\frac{t_o}{G_{t,o}} + \frac{t_i}{G_{t,i}}\right)\right)^{-1/2}
```

It holds within 2 % where the bond is five times $`1/\lambda`$ or longer. A shorter bond gains less.

An answer with these moduli also states each step's shear parameter, the $`\lambda`$ without the adherends' shear over the one with it, $`\sqrt{1 + s\,(G/\eta)(t_o/G_{t,o} + t_i/G_{t,i})}`$, the inverse of the ratio above (ADR-0238 amendment 4). Beside the share worked it gives the same numbers with the other share in use, a quarter beside a third: the two are what texts differ by.

<!-- code: adherend_shear_effect -->
<!-- code: with_adherend_shear -->

Two adherends that expand differently strain the bond when the joint changes temperature, with no load applied: a composite bonded to a metal at its cure temperature and cooled. With $`\alpha_o`$, $`\alpha_i`$ their coefficients of thermal expansion along the lap and $`\Delta T`$ the temperature less the one at which the joint is free of stress, each displacement gains its free strain, $`du_o/dx = N/S_o + \alpha_o\Delta T`$ and $`du_i/dx = (T - N)/S_i + \alpha_i\Delta T`$. The equation above keeps its $`\lambda`$, and only the force the outer adherend carries where nothing slips changes (Hart-Smith, NASA CR-112235, 1973; ADR-0130 amendment 5):

```math
P = \frac{T\,S_o + (\alpha_i - \alpha_o)\,\Delta T\,S_o S_i}{S_o + S_i}
```

The steps after the change are computed by `with_temperature`, and the boundary equations and the yielding lap's hold with this $`P`$. In a lap of one step of length $`2c`$ under the change alone, with no force on either end, the stress is largest at both ends, alike in size and opposite in sense:

```math
\tau(\pm c) = \pm\,\frac{G}{\eta\,\lambda}\,(\alpha_o - \alpha_i)\,\Delta T\,\tanh\lambda c
```

The stresses of the change and of the load add, each with its sign: the load relieves the bond at one end and strains it further at the other, and which end is which turns with the load's sense. With $`\tau_j`$ the stress at step boundary $`j`$ from the change alone, computed by `at_boundaries`, and $`b_j`$ that of a load of one, the bond is elastic for the loads

```math
\max_j\left(-\frac{\tau_j}{b_j} - \frac{\tau_p}{|b_j|}\right) \le T \le \min_j\left(-\frac{\tau_j}{b_j} + \frac{\tau_p}{|b_j|}\right)
```

computed by `elastic_range`: one limit in tension, another in compression. Where the range leaves out $`T = 0`$ the change alone has yielded the adhesive. `failure_lap` and `yielding_lap` raise the load on a bond that the change has left elastic; they refuse one it has yielded, since the load would strain part of the yielded length back. The change is taken as one step from a joint free of stress, which for a cured bond is near its cure temperature; the adhesive's creep, which relieves the stress, and the change of its constants with temperature are not worked.

<!-- code: with_temperature, at_boundaries, elastic_range -->

An adherend may break before the adhesive does. With $`F(x)`$ the force it carries and $`t`$ its thickness in the step, its stress is $`\sigma = F / t`$, even through the thickness, and it is held against the adherend's strength along the load, $`X_t`$ where it pulls and $`X_c`$ where it presses. The force's slope is the shear stress, so within a step it is largest at an end or where $`\tau = 0`$ between them. The place in an adherend nearest its strength, with the ratio there

```math
r(T) = \max_x \frac{|\sigma(x)|}{X}
```

is computed by `worst_stress`, and the load at which $`r(T) = 1`$ is computed by `break_load` (`repair/plate_failure.py`, ADR-0130 amendment 6). While the adhesive is elastic every stress is a constant, the temperature change's, and a part in proportion to $`T`$, so $`r`$ is the largest of a set of straight lines and passes 1 once from below; with no temperature change the load is $`T / r(T)`$ at any $`T`$. Past the adhesive's elastic limit the forces are those of `yielding_lap`, and the load is searched for between that limit and the load the adhesive fails at. The least of the two adherends' loads and the adhesive's is the load the lap is expected to fail at, and which of the three gives it is what fails first.

An adherend that carries the whole load, the inner one at the lap's start or the outer one at its end, takes no more than $`X\,t`$ there whatever the adhesive does; that load is computed by `whole_load`. Where the adhesive's plastic strain is not stated the lap is worked elastic past its limit too, and the answer is marked so: it is what the adherend would break at were the bond to hold that far, not a load the lap is known to reach. Where the plastic strain is stated and the adhesive fails first, that same elastic load is given beside the adhesive's own, said to be what the adherend would take in a bond that held (ADR-0238).

<!-- code: worst_stress, whole_load, break_load -->

An adherend may be stated by its plies instead. In a step it holds a stack of them, which the lap keeps flat, so the strain through the stack is the same and follows from its extensional stiffness $`\mathbf{A}`$ alone (section 8). Under a force $`N`$ along the load

```math
\boldsymbol{\varepsilon} = \mathbf{A}^{-1}\begin{bmatrix} N \\ 0 \\ 0 \end{bmatrix}, \qquad \boldsymbol{\sigma}_k = \mathbf{T}(\theta_k)\,\bar{\mathbf{Q}}_k\,\boldsymbol{\varepsilon}
```

computed by `ply_stresses` (`repair/ply_failure.py`, ADR-0130 amendment 7), and the step's modulus along the load is $`1 / (h\,a_{11})`$ with $`\mathbf{a} = \mathbf{A}^{-1}`$ and $`h`$ the stack's thickness, computed by `laminate_modulus`. Each ply's stresses are in proportion to $`N`$, so the criterion chosen gives the least $`N`$, pulling or pressing, that brings one ply to its strength; that force, the ply and its mode are computed by `ply_limits`. Divided by $`h`$ it is a strength along the load for that step, computed by `stack_strength`, and the load that brings the adherend to it is found by `break_load` as above, with a strength of its own in each step. It is the load at which the first ply fails, not the last the laminate carries.

**Each adherend's average stress** (ADR-0184 amendment 47). With $`n(x)`$ the force for each unit of width the adherend carries and $`t(x)`$ its thickness, $`\bar{\sigma}(x) = n(x) / t(x)`$, computed by `_carried_stress`: the largest over the ends of the steps, taken on both sides of each step boundary, and over the points the curve is drawn from, where the force turns back inside a step (as over a doubler, whose peak is found exactly), with the value $`T / t`$ past the bond where the adherend carries the whole load. It is an average through the thickness: a ply takes more or less by its angle, and a single lap's bending adds to it. The stiffnesses compared are $`E t`$ at each adherend's full end, a double lap's two outer ones together.

<!-- code: laminate_modulus, ply_stresses, ply_limits, stack_strength -->

Not covered: the bending of an adherend, which a lap on one side brings to every load; the stress raised at a hole or a cut; an adherend that yields or buckles; what a laminate carries after its first ply fails, and the plies' own stresses from the cure; peel stresses and the bending of an eccentric load path, but for one bond between even adherends (below); the variation of stress through the adhesive's thickness; the creep of an adhesive and the change of its constants with temperature; the bond's progressive failure once its adhesive has parted at one end, and what is left in a yielded bond when its load is taken off; an adherend that parts between its plies; anything that changes across the width. A lap's file and its answer in a unit system are read and written by `repair/lap_file.py`. A bonded joint stated on its own, two adherends of any material bonded along steps with one adhesive or several, is read and answered on the same model by `joint.py` (ADR-0184): each adhesive under the load stated and at its own elastic limit load, with the shear stress at both ends of every step and at equal divisions of it, and each adherend's force at every step boundary. The shear stress and both forces are also given at any place asked for, a step and how far along it or a distance from the joint's start, from the same closed form within the step; and the load each step's adhesive passes is the rise of the load-out adherend's force across it (ADR-0184 amendment 4). An adhesive stated with its plastic strain is answered past its elastic limit too, at the load it fails at and under the load stated (ADR-0184 amendment 21), and a joint whose adherends state their in-plane shear moduli under a shear load, alone or with a load along the joint (ADR-0184 amendment 22). A joint whose adherends state their transverse shear moduli is answered with their shear through the thickness and beside it without, and each adhesive may be worked over a range of bondline thicknesses (ADR-0184 amendment 23). A joint whose adherends state their coefficients of thermal expansion is answered after a temperature change, alone or with a load along it (ADR-0184 amendment 24). A joint whose adherends state a strength along it is answered with the load it is expected to fail at, what fails first and where, and what was not checked (ADR-0184 amendment 28), and one stated by its plies with the first ply to fail, its angle and its mode (ADR-0184 amendment 29). Its checks are in `engine/tests/test_joint.py`. A double lap may be stated whole (ADR-0184 amendment 34): one adherend, $`2t`$ thick, bonded on both faces to two of the other. The joint is the same on both sides of the plane through its middle, so each bond passes half the load $`T`$, and the joint is worked as one bond between an adherend $`t`$ thick and one of the two outside under $`T/2`$; every load of the answer is given back as the whole joint's, twice the half's, and the stresses are each bond's. Its checks are in `engine/tests/test_joint.py`, and a double lap's in `engine/tests/test_double_lap.py`: its half's answer with the loads doubled, a handbook's printed effect of the adherends' shear, and NASA's failure load of a long double lap. An adherend's strength is held against the stress in it, the same in the half as in the whole, and the middle adherend's plies are those of its whole thickness: a step that holds part of them has lost as many at each face.

Checks: `engine/tests/test_step_lap.py`. The cases of `engine/validation/repair_cases/` are worked without the engine in `engine/validation/closed_forms.py` by another route, the general solution of every step with its two constants from one linear system, and agree within $`10^{-9}`$; the yielding double lap is worked there zone by zone. One step equals Volkersen's formula; the shear stress integrates to the load and is the slope of the force; a uniform step cut in five gives the same answer; matching adherends give the same stresses from both ends; a step two metres long neither overflows nor loads its middle, and its elastic limit is the long overlap's; and the yielding bond's equation, marched inward by Runge-Kutta from the governing end, holds at 0.999 of the strength and fails at 1.001.

A lap whose adhesive yields is checked in `engine/tests/test_yielding_lap.py`: a long uniform overlap gives $`T_{\max}`$, with the governing end that of the softer adherend; one step between adherends of one stiffness gives the yielded lengths and the load of the closed form, worked again without the engine in `engine/validation/closed_forms.py`; stepped laps in tension and in compression satisfy the two first-order equations marched along them by Runge-Kutta; sixty laps of up to twelve steps carry a load equal to the adhesive's stress added up along them, and none is strained past what its adhesive takes; and the bond of a published worked example, a doubler on an aluminium skin (NASA CR-112238, 1973, Example 2), hands over the 3842 lb/in its report prints.

A lap under both loads is checked in `engine/tests/test_combined_lap.py`: on an unbalanced lap of three steps the two stresses are those of the general solution in `engine/validation/closed_forms.py`, worked with the moduli of each load, and their resultant and its place follow; a load held at any share of its limit leaves the other the value at which both together reach the strength; and the elastic limit envelopes a report draws for a beam's bonded web (DOT/FAA/AR-01/7, 2001, figure 17), twelve overlaps and bond thicknesses, meet the axes within 1 % of where the chart does.

### The bending and the peel of a lap of one bond

A pull enters along the middle of one adherend and leaves along the middle of the other, a distance $`e = (t_i + t_o)/2 + \eta`$ apart, so the lap turns towards the line of the load and its adherends bend. Each is a beam per unit width, stretched by $`N`$ with a stiffness $`A = E t`$ and bent by $`M`$ with $`D = E t^3 / 12`$, and the adhesive shears and stretches between them. With $`w`$ the deflection from the load-in side to the load-out side, $`d`$ the slip of one mid-surface past the other, $`h_i = (t_i + \eta)/2`$ and $`h_o = (t_o + \eta)/2`$ the bond's arms and $`g = (w_o - w_i)/2`$

```math
\begin{aligned}
N_i' &= -\tau, & N_o &= P - N_i, & d' &= \frac{N_o}{A_o} - \frac{N_i}{A_i} + \frac{h_i M_i}{D_i} + \frac{h_o M_o}{D_o}, & \tau &= \frac{G}{\eta}\, d \\
Q_i' &= -\sigma, & Q_o &= -Q_i, & w'' &= \frac{M}{D}, & \sigma &= \frac{E_a}{\eta}(w_o - w_i) \\
M_i' &= -Q_i + N_i w_i' + \tau (h_i + g), & M_o' &= -Q_o + N_o w_o' + \tau (h_o + g)
\end{aligned}
```

$`\sigma`$ is the peel. The terms $`N w'`$ are the load acting on the deflected shape. Outside the lap each adherend runs on alone for its free length $`L`$ to an end on the line of the load that can turn, so at the lap's ends $`M = P w`$ and $`w' = \pm k w / \tanh(k L)`$, $`k = \sqrt{P/D}`$, with $`w`$ measured from that line, and each adherend's own tip carries nothing. An adhesive with a plastic strain stated keeps $`\tau = \tau_p`$ past its elastic limit, and fails where its largest strain is $`\tau_p / G + \gamma_p`$. The states are computed by `bent_states`. The load at which a surface's stress $`N/t + 6|M|/t^2`$, the shear, the strain or the peel reaches its strength is computed by `loads_reaching` (`repair/bent_lap.py`, ADR-0184 amendment 46).

<!-- code: bent_states, loads_reaching -->

With both adherends alike the moment at the lap's ends is $`k P e / 2`$, and on a lap that is not long $`k`$ is Hart-Smith's $`1/(1 + \xi c + (\xi c)^2/6)`$, $`\xi = \sqrt{P/D}`$, $`c`$ half the lap (NASA CR-112236, equation 39). On a long lap that expression goes to zero; the equations here go to about $`1/(1 + 2\sqrt 2)`$, Goland and Reissner's limit.

What is taken: $`D = E t^3/12`$ bends the adherend as a beam. A wide plate is up to 10 % stiffer, which raises the surface stress by 1 to 2 % and lowers the peel. A laminate stated by one modulus is taken to have it evenly through its thickness. A free length that is not stated is taken as endless, and the answer says from what length on that holds, $`2/k`$ at the lowest load it gives a number for. A shorter one holds the stiffer adherend nearer to the line of the load and the thinner one bends the more: 2 mm on 12 mm with 100 mm free on each side peels at a quarter of the load of endless ones. So with one adherend stiffer than the other by more than twice its thickness ($`D`$ more than 8 times) the free lengths have to be stated. The adhesive's tensile modulus is $`3G`$ where it is not stated, the most Young's modulus can be. Between stiff adherends a thin film cannot draw in sideways and is stiffer than that the nearer its Poisson's ratio is to one half: at 800 MPa in shear and a ratio of 0.42 a solid model's peel is 8 % below to 8 % above, at 400 MPa up to 18 % above, on films of 0.1 to 1 mm; at 10 MPa and 0.49, 2.3 times. Below 300 MPa the peel is not given. The peel is an elastic adhesive's at every load, also where the shear has yielded: six solid models whose adhesive yields put it 3 to 50 % lower. A lap shorter than twice the thicker adherend is not worked: solved in two dimensions its peel is above the beam's by 11 % at 1.5 thicknesses and by 40 % at one.

Checks: `engine/tests/test_bent_lap.py` and `fea/tests/test_bent_lap_solid.py`. The moment is Hart-Smith's within 0.5 % on a short lap; his chart of metal joints (CR-112236, figure 17) is met within 7 % where thick laps peel and thin short ones bend to yield; seven joints, unequal, long, soft and yielded, give the states another program's boundary value solver gives. Against solid models in two dimensions followed as they turn, the largest shear is within 9 % and the largest peel within 14 %, most often below by a few percent, on eleven laps of three to fifty thicknesses; on four with short free lengths the moments are within 1 % and the peel within 2 %.

Adherends that shear through their thickness are checked in `engine/tests/test_adherend_shear.py`: a published double lap's largest stress falls by the factor of 1.56, about 36 %, that its handbook prints; one step is the closed form with the thicknesses in series; past the yield a uniform step is a lap of the softer adhesive with the same plastic strain, and a stepped lap satisfies its equations marched by Runge-Kutta; and a solution in two dimensions, worked there from bilinear elements, places the peak between the two answers.

A lap after a temperature change is checked in `engine/tests/test_temperature_lap.py`: the failure loads NASA CR-112235 prints for a double lap with a thermal mismatch, seventeen of them in tension and ten in compression, to the four places printed; the force that Example 4 of NASA CR-112238 has its composite carry, in tension and in compression; the handbook's thermal shear stresses for a carbon laminate on three metals, which are 4 to 5 % above this model's; a stepped lap's equations marched from end to end in both senses, elastic and at failure; and the change and the load added with their signs. The report's compression table is matched at its long overlaps. At its short ones, where the change turns the far end's strain against the load's, the report prints up to 6 % less than this solution, which the march confirms.

The load that breaks an adherend is checked in `engine/tests/test_plate_failure.py`: on stepped laps in tension and in compression, with a temperature change and without, and past the adhesive's yield, the lap's equations marched by Runge-Kutta from its start give each adherend's largest stress as its strength at the load found, within 0.1 %; on random laps a search along the whole lap finds no lower load; a published worked example, a doubler on an aluminium skin (NASA CR-112238, 1973, Example 2), breaks in the skin with the 900 lb/in through the bond its report prints; and a laminate joined by one ply of patch on each face breaks in the patch within 2 % of the load a report draws (DOT/FAA/AR-00/46, 2001, figure 59). Two and three plies of patch are not matched: the report draws loads 4 to 28 % of its own value above this model's, and its tests are 1 to 21 % above this model's. The adhesive constants it prints do not give its own drawn curves: at the shortest lap, yielded all along, they carry 1,000 lbf where the curve is at about 1,230.

A doubler is checked in `engine/tests/test_doubler.py`: a stepped one's equations marched by Runge-Kutta from its first tip leave no force at its far one, elastic, past the yield and at failure, pulled and pressed, with a temperature change and without; one step is the closed form above; and the published worked example (NASA CR-112238, 1973, Example 2) gives both loads its report prints through the bond, 900 lb/in as the skin gives out and 3842 lb/in as the adhesive does.

The equations of a stepped lap are checked in `engine/tests/test_joint_equations.py`, against a four-step joint's constants and rows written there, and in letters in `engine/tests/test_joint_formula_steps.py`: values put in the entries an engineer reads give the matrix the solver solves and its loads, for laps of two to seven steps and a doubler, and the shear stress is one on both sides of every place where steps meet. The load at a stated strain is the closed form of a yielded lap, and joints side by side are checked in `engine/tests/test_joint_cases.py` against closed forms and each joint worked alone.

An adherend stated by its plies is checked in `engine/tests/test_ply_failure.py`: a flat laminate worked there from the plies' stiffnesses, with nothing of the engine's, finds the same first ply, mode and load within 0.1 %, in tension and in compression; plies all along the load answer as one strength does, elastic and past the yield; and the plies a step holds follow from its thickness and from the side they end at.

**What would make a bond stronger** is found by trying it, computed by `improve_joint` (`joint_design.py`, ADR-0238 amendment 4). Every input, a length, a thickness, a modulus, the adhesive's shear modulus, strength and plastic strain, is moved by itself to 1.5 times its value and to its value over 1.5; a plain overlap is also cut into two and three equal steps, each adherend tapered evenly to its tip. Each is a whole joint worked as above, by the load it fails at or by the largest shear stress under the load stated. An input that moves the answer by a tenth or more makes a strong difference, one that moves it by less than 3 % next to none (`improve.py`). Two inputs moved at once are not tried.

**A bond left open** is chosen in the same way, computed by `design_joint`. A patch given by its ply starts at its tip with one ply and gains one in each step, up to 16; one of a stated thickness is one overlap. The full thickness reaches the length past the damage that the statement asks for, or one and a half times and twice that, and each ply drop is 1.1, 1.5 or 2 times the least one stated. Where a length has no rule it is a number of transfer lengths, $`3/\lambda`$, $`5/\lambda`$ or $`8/\lambda`$ past the damage and $`2/\lambda`$ or $`4/\lambda`$ for a drop. A laminate given by its modulus along the load is worked by that and its own strength, whatever its ply is said to be; one given by its ply and angles alone is worked from its plies (Section 6 for the modulus), the angles repeated in their order as plies are added. Every one that fits is worked with every material on offer, for the lowest of the adhesive's load and the adherends'; no patch more than 1.5 times as stiff as the part, $`E t`$ against $`E t`$, is taken further. The one of the least material within 5 % of the strongest is chosen or, where a load is asked for and the strongest is not, the lightest that carries it. Peel at the tips, the bending of a one-sided patch and the load that goes round the damage are left out, and the answer says so.

**The shortest overlap by a stated rule** (`design_joint` with `design.transfer_lengths`, ADR-0238 amendment 5). Where the statement gives the rule, so many transfer lengths $`k/\lambda`$ of elastic bond beside the plastic zone, the overlap is

```math
\ell = \frac{N_p}{n\,\tau_p} + \frac{k}{\lambda}
```

with $`N_p`$ the load the bond has to pass, $`n`$ the number of bonds, one or two, and $`\tau_p`$ the adhesive's shear strength. $`N_p`$ is the least load that anything breaks at in a bond 60 transfer lengths long, or the load asked for if it is less. Under a doubler, the bond passes only the doubler's share of it, $`E_o t_o/(E_i t_i + E_o t_o)`$ in that long bond, and $`\ell`$ is its reach from the middle to each edge. The joint of that length is then worked as above.

<!-- code: improve_joint, design_joint -->

Checks: `engine/tests/test_joint_design.py`. The joint chosen, worked by itself, gives the load the design states; no material on offer and no number of plies tried carries more where the strongest is asked for; and every length keeps to the limits stated.

## 17. Stepped patch repair (`repair/`)

A repair stated by a few numbers, the slice through it, and the stepped lap it makes (ADR-0131). The description is `repair/description.py`, the slice `repair/section.py` and the lap `repair/patch_lap.py`. A round piece of damage is cut out of a flat laminate from its top face in $`n`$ steps. The deepest step has the damage's diameter $`d`$, and each step above it is cut wider by the step length $`L`$ all round, which leaves a ledge to bond to. Steps are counted from the top face, step 1 the widest, and step $`j`$ is cut at the radius computed by `Repair.cut_radius_m`:

```math
R_j = \frac{d}{2} + (n - j)\,L
```

<!-- code: Repair.cut_radius_m -->

The ledges may each have their own length (ADR-0131 amendment 3): with $`L_1, \dots, L_{n-1}`$ listed from the widest step inward, ledge $`k`$ lying between the cuts of steps $`k`$ and $`k + 1`$,

```math
R_j = \frac{d}{2} + \sum_{k = j}^{n - 1} L_k
```

which is the line above when every $`L_k`$ is $`L`$. Wherever a single step length is still needed (the checks that the bondline is thinner than a step is long, and the slice's longest element), it is the shortest ledge.

Each step removes the same number of plies, of thickness $`g`$ together. The cavity is lined with adhesive of thickness $`\eta`$ and filled with one group of patch plies for each step, group 1 at the top; unless the description says otherwise the patch is the laminate's own material in the angles of the plies removed. Cover plies may lie over the patch and a ring of the laminate around it, reaching $`c`$ past the widest cut. They are of the patch's material unless the description gives them one of their own, typed or from the library, which brings its own ply thickness: the cover plies lie over the filled cut, so their thickness need not be the laminate's (ADR-0131 amendment 3).

**The slice.** The repair is cut along the load through its middle, and one half is described, $`r`$ from the middle outward and $`z`$ up from the bottom face of a laminate of thickness $`h`$. Every part is a rectangle there:

- a laminate ply runs outward from the radius its step is cut at, or from the middle when no step cuts it;
- the adhesive lies on each ledge, up each cut face, over the floor of a cavity that does not go through every ply, and between the cover plies and the laminate;
- patch group $`j`$ fills step $`j`$ inside the adhesive, out to $`R_j - \eta`$, and sits on the bondline, so the whole patch is raised by $`\eta`$ and its top plies stand $`\eta`$ above the laminate's top face; the cover plies lie flat over them;
- a cut through every ply has nothing under its deepest patch plies: the space of one bondline is left empty there.

The rectangles are computed by `regions`. What lies at one point is computed by `region_at`, by another route, first the level and then the radius, and a description whose two routes disagree anywhere is refused, checked by `check_regions`.

<!-- code: regions, region_at, check_regions -->

A round repair's part in the panel is its rectangle swept about the middle, of volume $`\pi (r_1^2 - r_0^2)(z_1 - z_0)`$, and a laminate ply is the panel's slab less the disc its step cuts. A flush repair may instead be a strip (ADR-0131 amendment 4): the slice through its middle is the same rectangles, and in the panel every one is a band across the whole width $`W`$ with its middle cut out straight across it, of volume $`2 (r_1 - r_0) W (z_1 - z_0)`$; a laminate ply a step cuts is two slabs, one each side of the cut, and the panel need only be longer than the strip. The area of each kind of part in the half slice, its volume in the panel and the lengths of the bondline are computed by `areas`, `volumes` and `bond_lengths`. With $`a`$ the half length of the panel and $`t_c`$ the thickness of the cover plies, the areas are

```math
A_{\text{laminate}} = a\,h - \sum_j R_j\,g, \qquad A_{\text{patch}} = \sum_j (R_j - \eta)\,g, \qquad A_{\text{cover}} = (R_1 + c)\,t_c
```

```math
A_{\text{adhesive}} = \sum_j R_j\,g + \eta\,(R_1 - \eta) - A_{\text{patch}} + \eta\,(c + \eta)\,[\text{cover}] - \eta\,(R_n - \eta)\,[\text{through}]
```

The second term of the adhesive's area is the top of the patch above the laminate's face, which the patch's own area counts; the bracketed terms apply with cover plies and with a cut through every ply.

<!-- code: areas, volumes, bond_lengths -->

**The lap.** Along the slice from the repair's edge inward, the patch and the laminate are bonded ledge by ledge, and each stretch is one step of a stepped lap (Section 16): under the cover plies' overlap, the cover plies over the whole laminate; on the ledge of step $`j`$, the cover plies and patch groups 1 to $`j`$ over the laminate less the plies steps 1 to $`j`$ removed; and over the floor, the whole patch over the plies left under it, as far as the repair's middle. The middle is a plane of symmetry, so the lap ends there with no shear stress. A cut through every ply has no floor, and its lap ends at the deepest cut, where the laminate ends and the patch carries the whole load. The steps are computed by `lap_steps`.

Over a ledge the outer stack is the patch's groups and the cover plies together, each ply of its own material, so its stretching matrix $`A_o`$ is the sum of the patch's and the cover's.

An adherend's stiffness in a step has to count plies at an angle. Where the load has passed across, the patch and the laminate strain alike, as one bonded section pulled along $`x`$ and free to contract and to shear as a whole. With $`A_o`$ and $`A_i`$ the stretching matrices of the two stacks (Section 3) and $`a = (A_o + A_i)^{-1}`$, that strain per unit load is the first column of $`a`$, so the outer stack carries the fraction $`f`$ of the load and the two stiffnesses are computed by `shared_stiffnesses`:

```math
f = (A_o\,a)_{11}, \qquad S_o = \frac{f}{a_{11}}, \qquad S_i = \frac{1 - f}{a_{11}}
```

They add up to the section's own stiffness $`1/a_{11}`$, so the force $`P`$ the patch carries where the strains are alike is exact. A ply at an angle counts for what it carries inside the bonded section, held from shearing by the plies around it: a 45° ply over a quasi-isotropic laminate carries about two and a half times what it would alone. A stack of plies all at 0° gets $`E_1 t`$. Coupling of stretching with bending is left out, as the lap model leaves bending out. The repair's lap under a load, solved, is computed by `repair_lap`.

<!-- code: lap_steps, shared_stiffnesses, repair_lap -->

**A pocket filled with resin.** A flush repair's deepest step may be cast full of a stated resin in place of patch plies (ADR-0199), isotropic, of Young's modulus $`E_r`$ and Poisson's ratio $`\nu_r`$: the pocket. The resin is cast against the cut, so no adhesive lines the pocket's floor or its cut face; it fills the pocket out to $`R_n`$ and up to the ledge of step $`n - 1`$, and the adhesive on that ledge runs on over the resin's top from the middle. The resin's last $`\eta`$ against the cut face is a rectangle of its own, so that a solve may read that butt joint as it reads the adhesive's on the other cut faces. The patch has a group for each of steps 1 to $`n - 1`$, in the angles of the plies removed above the pocket unless said. A pocket needs a step above it and plies under it: at least two steps, and a cut that does not go through. In the half slice the resin's area is $`R_n g`$, the patch's is $`\sum_{j < n} (R_j - \eta) g`$, and the adhesive is the same envelope as above less the patch and the resin:

```math
A_{\text{resin}} = R_n\,g, \qquad A_{\text{adhesive}} = \sum_j R_j\,g + \eta\,(R_1 - \eta) - A_{\text{patch}} - A_{\text{resin}} + \eta\,(c + \eta)\,[\text{cover}]
```

The bondline has no floor and no cut face of step $`n`$; it has a stretch over the resin, $`R_n`$ long, which `bond_lengths` gives under its own name. The lap's last stretch runs over the pocket from $`R_n`$ to the middle: the whole patch over the plies left under the pocket, with the resin between them shearing in series with the adhesive (Section 16), a layer $`g / G_r`$. The resin's own stretching along the load is left out of the lap: its modulus is a few hundredths of a ply's, and the slice (`fea/docs/theory.md`, Section 11) shows the share it carries.

**Plies that may part.** A description may say that the patch's plies may part from each other (ADR-0200): between every two of the patch's plies and cover plies that lie one on the other, or only where one group lies on another, each step's plies one group and the cover plies one. Each place is a line of the half slice at the height where the lower ply's top is the upper ply's bottom, from the middle out to where the shorter of the two ends: in a flush repair the patch plies of step $`j`$ reach $`R_j - \eta`$, and a cover ply lies on them over that length. The laminate's own plies are given no line, so a laminate that splits between its plies at a ledge is not followed. The law between the two sides is stated in full, as the adhesive's is for its bond: a stiffness in peel $`K_n`$ and in shear $`K_s`$, as a stress per length, a strength in each, $`F_n`$ and $`F_s`$, and a fracture energy in each, $`G_n`$ and $`G_s`$, each energy above the energy the law holds at its strength,

```math
G_n > \frac{F_n^2}{2 K_n}, \qquad G_s > \frac{F_s^2}{2 K_s}
```

so that it softens after its peak. The strengths and energies are always stated. The two stiffnesses are a penalty that holds the plies together until they soften, not a property of the resin, and may be left out together (ADR-0200 amendment 1); the repair then sets them as Turon, Dávila, Camanho and Costa do (NASA/TM-2005-213547, eq. 13),

```math
K_n = \alpha\,\frac{E_3}{t}, \qquad K_s = \alpha\,\frac{G_{13}}{t}, \qquad \alpha = 50
```

with $`E_3`$ and $`G_{13}`$ the lower of the patch's and the cover plies' and $`t`$ the thinnest of what lies beside a line: a ply where every two plies may part, a group where only groups may. At $`\alpha = 50`$ the line takes less than 2 % of the plies' stiffness through their thickness (their Fig. 4); a material with no constants through its thickness is refused, with the two stiffnesses to state. The energies are then checked against the stiffness set. The lines and the stiffness set are computed by `interfaces` and `Repair.delamination_stiffness`; the slice follows them in `fea/` (`fea/docs/theory.md`, Section 13.5).

<!-- code: interfaces, Repair.delamination_stiffness -->

**The panel without its repair.** A repair is judged against the panel it mends, so the run that carries a repair until it cannot hold its load carries the same panel with no repair too (ADR-0141 amendment 3): its half slice is the laminate's plies whole, each one rectangle from the middle, $`r = 0`$, to the end of the panel, half its length from the middle, none cut and nothing bonded on. The rectangles are computed by `unrepaired_regions`; the slice follows them in `fea/` (`fea/docs/theory.md`, Section 13.7).

<!-- code: unrepaired_regions -->

**A patch bonded on top.** The description states a second kind of repair, an external one (ADR-0131 amendment 1). Nothing is cut in steps: the damage is cut out as a round hole of diameter $`d`$ through every ply, and a patch made flat is bonded on the laminate's top face over it, its longest plies on the bondline and each step above shorter by the step length $`L`$ at each edge. Its steps are counted from the laminate up, step 1 the longest, and with $`c`$ now the overlap of the shortest plies past the hole's edge, step $`j`$ reaches

```math
R_j = \frac{d}{2} + c + (n - j)\,L
```

from the middle, by the same `Repair.cut_radius_m`. The patch's plies may be of another material and of any thickness, and the patch is round, or a strip: a band across the panel's whole width, stepped along the load only. In the half slice every laminate ply runs from the hole's edge outward, one layer of adhesive lies on the top face from the hole's edge to $`R_1`$, and group $`j`$ of the patch lies on it out to $`R_j`$; the hole is empty under the patch. With $`g`$ the thickness of one step's patch plies,

```math
A_{\text{laminate}} = \Bigl(a - \frac{d}{2}\Bigr) h, \qquad A_{\text{adhesive}} = \Bigl(R_1 - \frac{d}{2}\Bigr) \eta, \qquad A_{\text{patch}} = \sum_j R_j\,g
```

In the panel a round patch is discs and its adhesive a ring; a strip patch's plies are bands $`2 R_j`$ long across the width $`W`$, of volume $`2 R_j W g`$, and its adhesive the band $`2 R_1`$ long less the hole's disc. The lap runs on the top face from the patch's edge inward: under the ledge of step $`j`$, patch groups 1 to $`j`$ over the whole laminate for one step length, and last the whole patch over the whole laminate for the overlap $`c`$. It ends at the hole's edge, where the laminate ends and the patch carries the whole load, and each stack's stiffness is its share of the bonded section's as above; two stacks of one Poisson's ratio, both at 0°, get their plain $`E t`$. This lap is the strip through the hole's middle: where laminate is left beside the hole, as under a strip patch on a panel wider than the hole, that laminate carries load past the hole and the lap does not count it, so the lap's load at the adhesive's elastic limit is low for the panel as a whole.

Not covered, and refused where the description could state it: flush patch plies thicker or thinner than the laminate's, a scarf (a taper without ledges), steps of different lengths, a flush repair that is not round, a curved laminate, a backing under a cut through every ply, an external patch laid shortest ply first, a patch on both faces, and damage left in place under an external patch. The lap is one line through a round repair: it does not see the load that flows around the repair in the panel, the stress concentration at the cut, or anything that changes around the repair's edge. The length bonded on a ledge is taken as the step length; the adhesive on the cut faces carries no load in the lap. The slice is solved by finite elements in `fea/` (ADR-0132; `fea/docs/theory.md`, Section 11), from the plies as solids of Section 18. Its bond is followed past the elastic limit there too (ADR-0140; `fea/docs/theory.md`, Section 12), for which the description's adhesive states two more numbers, its fracture energies in peel and in shear, beside its two strengths. A repair's file and its report in a unit system are read and written by `repair/repair_file.py`.

**A repair described in words.** A description may be stated in one change from the engineer's words (ADR-0136 amendment 2): each value under its path of the repair file, in the unit written beside it, converted by the engine into the file's units. Units stated become the file's, every value kept converted, so the repair and its answer stay the same. A material stated is a new one; a ply isotropic in its plane is stated by $`E`$ and $`\nu`$, and

```math
E_1 = E_2 = E, \qquad \nu_{12} = \nu, \qquad G_{12} = \frac{E}{2 (1 + \nu)}
```

and isotropic in every direction also $`E_3 = E`$, $`G_{13} = G_{23} = G_{12}`$ and $`\nu_{13} = \nu_{23} = \nu`$. A layup of plies isotropic in their plane may be stated by their number alone, at 0°, since their angle changes nothing; any other ply's angles are stated. Nothing else is filled in: the reader refuses a description that leaves out what it needs. The description stated and each value in the file's units are computed by `describe_repair` and `in_units`.

<!-- code: describe_repair, in_units -->

Checks: `engine/tests/test_patch_repair.py`. The lines where the patch's plies may part lie on the faces of the plies' rectangles: in flush repairs of one and two plies a step, with cover plies, with a pocket of resin, and in a patch bonded on top, each line's height is the lower ply's top and the upper ply's bottom and its ends are where the shorter ply ends; between groups only the lines where groups meet remain. One case, a cross-ply patch over a pocket filled with resin, is worked by the same closed form with the resin's area and volume and its layer in series over the pocket; the engine agrees within $`10^{-9}`$, its envelope is the plain repair's, filled, and a layer in series equals a thicker bondline to the last digit. Two of the cases of `engine/validation/patch_repair_cases/` are external patches, a strip of another material and ply thickness and a round one of the laminate's own ply, worked without the engine by `external_patch_repair` in `engine/validation/closed_forms.py`; over four external repairs the rectangles do not overlap, the two routes agree, and the areas, the volumes and the bondline equal the sums above. The cases of `engine/validation/patch_repair_cases/`, cross-ply laminates so that the stiffnesses can be written by hand, are worked without the engine in `engine/validation/closed_forms.py`: the sizes, areas and volumes from the sums above, each stack's stiffness as $`A_{11} - \nu A_{12}`$ with $`\nu`$ the contraction of the bonded section, and the lap by the general solution of every step with no shear stress at the middle; the engine agrees within $`10^{-9}`$. Over nine repairs (with and without cover plies, through and not, one or two plies a step) no two rectangles overlap, a grid of points over the slice gives the same part by both routes, and the areas and volumes equal the sums; the two stiffnesses of a bonded section add up to the section's and are the forces the stacks carry when the section is strained; a patch in the laminate's own angles restores the laminate's stiffness on every ledge; a lap of one step ending at a plane of symmetry equals its closed form. The mesh and the solids of the same rectangles are measured back in `fea/tests/test_repair_shape.py`.

## 18. The repair's plies as solids (`repair/solid.py`)

The finite element solve of a repair's slice (ADR-0132; `fea/docs/theory.md`, Section 11) carries stress through the thickness, which the laminate theory of Sections 1 to 3 leaves out. Each ply is then a solid with nine constants: the four of its plane and five through the thickness, $`E_3`$, $`G_{13}`$, $`G_{23}`$, $`\nu_{13}`$ and $`\nu_{23}`$. The slice's axes are $`x`$ along the load, $`y`$ across the panel's width and $`z`$ through the thickness; a ply's are 1 along its fibres, 2 across them in the ply and 3 through the thickness. Stresses and strains are listed in the order $`xx, yy, zz, yz, xz, xy`$ (11, 22, 33, 23, 13, 12 in the ply's axes), the shear strains engineering ones.

In its own axes a ply's strains for its stresses are computed by `ply_compliance`:

```math
\begin{bmatrix}\varepsilon_1\\ \varepsilon_2\\ \varepsilon_3\end{bmatrix} =
\begin{bmatrix} 1/E_1 & -\nu_{12}/E_1 & -\nu_{13}/E_1\\ -\nu_{12}/E_1 & 1/E_2 & -\nu_{23}/E_2\\ -\nu_{13}/E_1 & -\nu_{23}/E_2 & 1/E_3 \end{bmatrix}
\begin{bmatrix}\sigma_1\\ \sigma_2\\ \sigma_3\end{bmatrix}, \qquad
\gamma_{23} = \frac{\tau_{23}}{G_{23}}, \quad \gamma_{13} = \frac{\tau_{13}}{G_{13}}, \quad \gamma_{12} = \frac{\tau_{12}}{G_{12}}
```

and its stiffness $`\mathbf{C}`$ is the inverse. A description whose nine constants do not make a material, one that could give out work when strained, is refused: the three by three matrix above has to be positive definite. A unidirectional ply is the same in every direction across its fibres, so one number more, $`\nu_{23}`$, gives all five, computed by `tape_through_thickness`:

```math
E_3 = E_2, \qquad G_{13} = G_{12}, \qquad \nu_{13} = \nu_{12}, \qquad G_{23} = \frac{E_2}{2\,(1 + \nu_{23})}
```

A fabric ply is not the same across its thickness as in its plane, and states all five.

<!-- code: ply_compliance, tape_through_thickness -->

**Turned to its angle.** A ply at $`\theta`$ has its axis 1 turned from $`x`$ toward $`y`$ about $`z`$. With $`\mathbf{a}`$ the matrix whose columns are the ply's three axes in the slice's, the stiffness as a fourth-order tensor turns in each of its four directions, computed by `turned_stiffness`, and a ply's stiffness in the slice's axes from its material and angle is computed by `ply_stiffness`:

```math
C'_{ijkm} = a_{ip}\,a_{jq}\,a_{kr}\,a_{ms}\,C_{pqrs}, \qquad
\mathbf{a} = \begin{bmatrix}\cos\theta & -\sin\theta & 0\\ \sin\theta & \cos\theta & 0\\ 0 & 0 & 1\end{bmatrix}
```

A turned ply couples $`xx`$, $`yy`$ and $`zz`$ with the shear $`xy`$, and $`yz`$ with $`xz`$. The adhesive is isotropic, from its shear modulus $`G`$ and Poisson's ratio $`\nu`$; with $`\lambda = 2G\nu/(1 - 2\nu)`$ a direct stress is $`(\lambda + 2G)`$ times its own strain and $`\lambda`$ times each of the other two, computed by `adhesive_stiffness`. A pocket's resin (ADR-0199) is isotropic the same way, from its Young's modulus $`E_r`$ and Poisson's ratio $`\nu_r`$ with $`G_r = E_r / (2 (1 + \nu_r))`$, computed by `resin_stiffness`.

<!-- code: turned_stiffness, ply_stiffness, adhesive_stiffness, resin_stiffness -->

**Free through its thickness.** A layer with no stress on $`zz`$, $`yz`$ or $`xz`$ has those three strains solved for and put back. With $`k`$ the kept rows $`xx, yy, xy`$ and $`f`$ the freed ones, computed by `plane_stress_stiffness`:

```math
\bar{\mathbf{Q}} = \mathbf{C}_{kk} - \mathbf{C}_{kf}\,\mathbf{C}_{ff}^{-1}\,\mathbf{C}_{fk}
```

For a ply this is the transformed reduced stiffness of Section 2, whatever its five through-thickness constants are.

**The far field.** Far from the repair the laminate is one flat plate under the load $`N`$ per unit width. In the slice it is held flat, it is free to contract across its width (no force across it), and it does not shear in its plane. With $`A_{11}`$, $`A_{12}`$ and $`A_{22}`$ the sums of each ply's $`\bar Q`$ times its thickness, the strains and each ply's stress along the load are computed by `far_field`:

```math
\varepsilon_x = \frac{N}{A_{11} - A_{12}^2 / A_{22}}, \qquad \varepsilon_y = -\frac{A_{12}}{A_{22}}\,\varepsilon_x, \qquad \sigma_x^{(k)} = \bar Q_{11}^{(k)}\,\varepsilon_x + \bar Q_{12}^{(k)}\,\varepsilon_y
```

For a laminate that is balanced and symmetric ($`A_{16} = A_{26} = 0`$, $`\mathbf{B} = 0`$) this is the laminate theory's response to the load alone (Section 4). A laminate that is not balanced would shear under the load if free to; the slice keeps it from shearing, and the force that takes is not reported.

<!-- code: plane_stress_stiffness, far_field -->

**A ply's own stresses.** From a ply's six strains in the slice's axes, its stresses there are its stiffness times them, and the stress tensor is then turned into the ply's axes, $`\boldsymbol{\sigma}_{123} = \mathbf{a}^T \boldsymbol{\sigma}_{xyz}\,\mathbf{a}`$, computed by `ply_axis_stress`. The three in-plane ones, $`\sigma_1`$, $`\sigma_2`$ and $`\tau_{12}`$, go to the strength ratios of Section 5.

<!-- code: ply_axis_stress -->

Checks: `engine/tests/test_repair_solid.py`. The case of `engine/validation/repair_solid_cases/`, a ply different in all three directions turned 30° and a laminate $`[0/30/-30/90]`$ of it, is worked without the engine by `turned_solid_ply` in `engine/validation/closed_forms.py`, from the orthotropic solid's stiffnesses written out and the textbook's term-by-term rotation, with no matrix inverse and no tensor rotation; the engine agrees within $`10^{-9}`$. A ply in its own axes returns its nine constants; a turned ply free through its thickness equals `rotation.py`'s transformed reduced stiffness at seven angles; a quarter turn swaps the ply's axes, turning back returns the stiffness, and an isotropic stiffness does not change; the far field of a balanced symmetric laminate equals `response.py`'s answer under the load alone, and that of an unbalanced one still carries the load; a ply's own stresses equal the laminate theory's when it is free through its thickness. Constants that do not make a material, a missing constant and a file that states them wrongly are refused in words.

## 19. Bolted joint (`bolted.py`)

<!-- also: bolted patch, fastener, rivet, end bolts carry more, bearing, net section, shear-out, edge distance, bypass load, stress concentration at a bolt hole, half-joint method, rows of bolts -->

Two plates held by bolts in one or several rows, in tension, or a skin with a hole in it and the patch bolted over it (ADR-0236). The load $`N`$ per unit width comes in through the inner member and leaves through the outer one. In double shear there are two outer members, one on each face, so the bolt is cut on $`n = 2`$ planes; in single shear $`n = 1`$. A strip of width $`B`$ is worked: the joint's whole width with the $`m_r`$ bolts counted across it in row $`r`$, or one pitch with one bolt.

**The bolts' loads.** Bolts in one row share its load equally. With several rows each bolt is a spring between the two members, and each member a bar between the rows. Row $`r`$ passes the share $`s_r`$ of the load, with slip $`s_r / (m_r K)`$ for a unit load. Between rows $`r`$ and $`r + 1`$, a distance $`L_r`$ apart, the inner member stretches by the force still in it and the outer by the force already passed to it, computed by `spring_loads`:

```math
\frac{s_r}{m_r K} - \frac{s_{r+1}}{m_{r+1} K} = \frac{1 - S_r}{k_{i,r}} - \frac{S_r}{k_{o,r}}, \qquad S_r = \sum_{j \le r} s_j, \qquad S_{last} = 1, \qquad k_{i,r} = \frac{E_i t_i B}{L_r}, \quad k_{o,r} = \frac{n E_o t_o B}{L_r}
```

The end bolts carry the most because the plates stretch. Beside the first row one member still carries the whole load and stretches a lot, while the other has only begun to take it and hardly stretches, so the two slide past each other there and push that bolt further than the next one. The same happens at the last row with the members' parts exchanged. In the middle both members carry about half the load and stretch alike, so the middle bolts are pushed less. Stiffer plates stretch less and softer bolts give more, and either evens the load out. Each row added takes less off the end bolts than the one before, since the load still enters at the ends.

A bolt's stiffness $`K`$ is stated, or found by Huth's formula, computed by `huth_stiffness`:

```math
\frac{1}{K} = \left(\frac{t_i + t_o}{2 d}\right)^{a} \frac{b}{n} \left(\frac{1}{t_i E_i} + \frac{1}{n\,t_o E_o} + \frac{1}{2\,t_i E_b} + \frac{1}{2 n\,t_o E_b}\right)
```

with $`a = 2/3, b = 3.0`$ for bolted metal, $`a = 2/5, b = 2.2`$ for riveted metal and $`a = 2/3, b = 4.2`$ for bolted graphite/epoxy. In double shear $`t_i`$ is the middle plate's whole thickness and $`K`$ the whole bolt's. The half-joint method takes the same formula, $`n = 2`$ kept, on half the middle plate and one outer plate, and doubles it. It makes the bolts stiffer, so its end bolts carry more.

The same springs and bars can be written as one matrix, computed by `stiffness_matrix`: the points are the inner and the outer member at every row, each bar and each bolt adds its stiffness to the two points it joins, and one point is held, the outer member's last row or, where asked for, the inner member's first. With $`u`$ the points' movements along the load and $`f`$ the load on the free end, $`K u = f`$, and the load on a bolt row is $`m_r K\,(u_{i,r} - u_{o,r})`$, the same as from the equations above (ADR-0236 amendment 1). A joint in double shear whose loads are counted on half of it, half the middle plate and one cover plate, is answered so: every load is half of the whole joint's, and every stress the same.

**The checks.** A joint fails in one of four ways. In bearing the bolt crushes the plate at the hole's wall. Across the net section the plate parts between the holes, where the hole raises the stress at its edge. In shear-out the bolt tears a piece out of the plate's end, which an edge distance large enough prevents. Or the bolt itself is sheared. The bypass load is what a plate carries past a bolt to the next one. With $`P_r = N B s_r / m_r`$ on a bolt of row $`r`$, $`D`$ the hole's diameter, $`w = B / m_r`$ the width for each bolt and $`f_r`$ the share of the load the member carries through its section at the row ($`1 - S_{r-1}`$ in the inner member, $`S_r`$ in the outer), the stresses are, with $`t`$ the member's thickness, both outer plates' together:

```math
\tau_{bolt} = \frac{P_r}{n \pi d^2 / 4}, \qquad \sigma_{br} = \frac{P_r}{d\,t}, \qquad \sigma_{net} = K_{te} \frac{N B f_r}{t (B - m_r D)}, \qquad \tau_{so} = \frac{P_r}{2 t\,(e - D/2)}
```

The shear-out length is counted to the plate's end or, for a hole behind another, to the next hole's edge; a row nearer than a hole's diameter is staggered, with no hole behind another, and the row after it is taken. Each member may have a distance $`e`$ to its end of its own, which its $`K_{te}`$ follows too. Shear-out is checked only where the member's in-plane shear strength is stated; where it is not, see below. $`K_{te}`$ is stated for the member, or found for an isotropic strip loaded by a bolt, computed by `loaded_hole_concentration` (NASA CR-144899, equations (1) and (2); printed again in CR-3711):

```math
K_{te} = 2 + \left(\frac{w}{D} - 1\right) - 1.5\,\frac{w/D - 1}{w/D + 1}\,\Theta, \qquad \Theta = 1.5 - \frac{0.5}{e/w} \ \ (e \le w), \qquad \Theta = 1 \ \ (e \ge w)
```

or $`K_{te} = w/D + D/w`$ where the engineer asks for it. Fibrous composites relieve part of the peak before they fail: $`K_{tc} = 1 + C\,(K_{te} - 1)`$ where the engineer states $`C`$; it is never assumed. It is taken from a stated $`K_{te}`$ too, and is the composite member's alone; where none is said to be a composite, it is that of each member not said to be a metal (ADR-0236 amendment 6). A metal member with a strength in tension and none in bearing is checked in bearing at its strength in tension, which is below what metals bear at, and the answer says so.

**What is stated decides what is worked** (ADR-0236 amendment 3). The shares $`s_r`$ may be stated, or follow from bolt loads stated, $`s_r = m_r P_r / \sum_j m_j P_j`$, or be equal for every bolt where the engineer says so, $`s_r = m_r / \sum_j m_j`$; no stiffness enters then. One member alone may be stated, and only its checks are worked. With no width stated every load is the whole force, and the net section is left out. Where the engineer asks for the plain average, $`K_{te} = 1`$. That is also taken for a metal with no edge distance stated, and for a metal with one the lowest load at $`K_{te} = 1`$ is given beside the failure load, as a metal evens the stress out by yielding at the hole.

**What is not checked** (ADR-0236 amendment 5). Where a value left out keeps a check from being worked, the lowest load found, $`N_1`$, is the most the joint can carry, and the report says so (`at_most`). For each such check it gives the strength under which it would come first, $`\sigma(N_1)`$, and the one that carries the load stated, $`\sigma(N)`$, both from the stresses above; where the distance to the end is what is missing, it gives that distance, $`e = D/2 + P / (2 t S)`$ with $`S`$ the shear strength. Shear-out with no strength stated is taken as kept from coming first where the length behind every hole is at least $`e_{rule} - D/2`$, with $`e_{rule} = 2 d`$ in metals and $`3 d`$ in composites, and where $`\tau_{so}(N_1)`$ is at most half of a metal's strength in tension, or 50 MPa in any other plate. The half is lower than the shear strength of the structural metals, and 50 MPa lower than that of a carbon or glass ply in its plane, the least a laminate of them has; both decide only what is said, and no load is worked from them.

**A total force** $`F`$ is kept as one: $`N = F / B`$ with $`B`$ the joint's width, or the spacing times the bolts counted across the load. With neither stated, one line of bolts carries all of it, and the answer says so. A force on each strip of a width $`b`$ is $`N = F / b`$ (and so is one whose width nobody has called the joint's, until the joint has another width and the question is asked), whatever the joint's width.

**A factor of safety** (ADR-0236 amendment 7). With a factor $`FS \ge 1`$ on the load, `bolted_report` gives $`MS = N_{fail} / (FS \cdot N) - 1`$ beside $`N_{fail} / N - 1`$, and the load the factor allows, $`N_{fail} / FS`$. The loads and stresses are those of $`N`$ itself. The strength or distance that $`N`$ needs, the size found below and the load a design must carry are for $`FS \cdot N`$. A ratio within $`10^{-8}`$ of $`FS`$ keeps it.

**What one bolt carries, and a net section nothing settles** (ADR-0236 amendment 8). One bolt of row $`r`$ carries $`N_f\,B\,s_r / m_r`$ when the check of the load $`N_f`$ is reached. Where neither a member's distance to the end nor its material is stated, its net section is worked with $`K_{te} = 1`$ and the answer says that a composite fails at less.

**One bolt, with no number of bolts stated** (ADR-0236 amendment 9). `one_bolt` gives the force on a bolt at each strength, which no count enters: $`P = n\,\tfrac{\pi}{4} d^2 S_b`$ in shear over its $`n`$ planes, $`P = d\,t\,S_{br}`$ in bearing on a member of thickness $`t`$ (both outer plates' in double shear), and $`P = 2\,t\,\ell\,S`$ in shear-out, with $`\ell`$ the least length of plate behind a hole of any row. The net section, the failure load and every margin turn on the count and are not given.

**One size from the load** (ADR-0236 amendment 4). `size_bolted` finds the least value $`x`$ of a thickness, a diameter, a distance to the end or a count, or the largest spacing across the load, with $`\min_i N_i(x) \ge N`$ over all checks $`i`$. The range from 0.1 mm to 3.2 m is stepped through and the first value that carries the load is closed in on by halving; a count is tried one by one. A bolt of another diameter has a new hole with the clearance $`D - d`$ of the hole stated, here, in a design and in a trial of what helps.

**Another bolt in a joint that has its holes** (ADR-0236 amendment 6). The bolt can go in the hole there is, $`D`$ as it was, or in a new one, $`D' = D + d' - d`$. The hole enters the net section, $`K_{te}`$ and shear-out, and $`K_{te}`$ falls as the hole grows, so either may be the weaker. The sentence says which it is; where it does not, both joints are worked and the lower failure load is the answer. Where the two loads are equal, as where the bolts decide, each stress given is the higher of the two, and in every case the strength asked for to rule out a way of failing that is not checked is the higher.

Each stress grows with $`N`$, so each check has the load at which it reaches its strength, computed by `Bolted.checks`; the lowest of them is the joint's failure load. The first bolt or hole to fail ends the joint: no load is moved to the other bolts.

<!-- code: spring_loads, huth_stiffness, loaded_hole_concentration, Bolted.checks -->

**A bolted patch.** The strip through the middle of the hole is worked. The skin is cut there, so its whole load passes into the patch through the rows on one side of the hole and back through those on the other, which are their mirror image: one side is a bolted joint with the skin as its inner member. The load that flows around the hole is left out.

**What would make it stronger, and a layout left open** (`bolted_design.py`, ADR-0236 amendment 1). Every input is moved by itself as Section 16 does for a bond, with a row and a bolt across more and fewer, computed by `improve_bolted`, and ranked by the load the joint fails at or by the load on its most loaded bolt; a value that breaks a design rule the joint met is marked and not proposed. A layout left open is computed by `design_bolted`: the spacings and the distances to the edges are the least that the published rules ask for, computed by `rule_distances`, and one to six rows, every number of bolts that fits across the width, and every material and thickness on offer are worked. The one with the fewest bolts and then the least material within 2 % of the strongest is chosen or, where a load is asked for and the strongest is not, the lightest that carries it.

<!-- code: stiffness_matrix, rule_distances, improve_bolted, design_bolted -->

Checks: `engine/tests/test_bolted.py`, `engine/tests/test_bolted_design.py`. Eleven single-bolt tests of NASA CR-144899 (table II, quasi-isotropic graphite/epoxy), at three widths, fail the way the calculation says and within 9 % of its load, with $`C = 0.26`$ from another programme (CR-3711) and one bearing strength for all. The five-bolt example of NACA TN 1051 (appendix B) is reproduced within 0.002 of the load, and the end bolts' loads it measured in three joints within 5 %; the half-joint method is 4 to 9 % above the measurements. The rows of the three- and four-bolt joints of AIAA 2004-1703, solved there around each hole, are within 0.035 of the load. No published strength of a bolted patch has been compared.

## 20. Flush scarf repair (`scarf.py`, `repair/taper_lap.py`)

A damage is cut out with sloped sides and a patch with matching sides is bonded in, flush with the face, or two parts are joined on such a slope (ADR-0243). The slope is said as $`N`$ to 1: its length $`L`$ along the load over its depth $`d`$. The patch, the outer adherend, has its feather edge at $`x = 0`$ on the face and reaches its whole thickness at $`x = L`$, where the laminate has thinned by $`d`$.

**The bond.** Both adherends stretch and the adhesive shears, as in Section 16, with stiffnesses that change along the slope. With $`u`$ the displacements, $`s = u_o - u_i`$ the slip, $`m = (\alpha_i - \alpha_o)\,\Delta T`$ and $`\eta`$ the bond's thickness:

```math
N_o = K_o(x)\,u_o', \qquad N_i = K_i(x)\,(u_i' - m), \qquad N_o' = \tau(s/\eta) = -N_i', \qquad N_o + N_i = N
```

$`\tau`$ is $`G s / \eta`$ up to the adhesive's shear strength $`\tau_p`$ and holds it from there. In a stretch of the slope each $`K`$ runs in a straight line between its two ends, computed by `TaperLap`: finite elements along the lap, quadratic in $`u`$, short where the stress changes fast. Where the scarf goes through the whole thickness the patch carries all of $`N`$ at its end, and where both adherends are alike the shear stress is even, $`\tau = N/L`$. Where it goes part of the way the lap runs on along the pocket's floor to the damage's middle.

**Strain at an edge.** An adherend's strain at $`x`$ is its force there, the bond's stress summed from the end where it carries nothing, over its stiffness. At a feather edge both are zero and the strain is $`\tau / K'`$.

**Plies.** The slope ends one ply after another, so the lap has a stretch between any two ends. All the plies at a section stretch and contract together. With $`a = A^{-1}`$ of the whole section and $`r = (a_{11}, a_{12}, a_{16}) / a_{11}`$ its strains for one along the load, a stack's stiffness is $`K = (A_\text{stack}\, r)_1`$, and its plies are checked at the strains $`r\,\varepsilon`$, with $`\varepsilon`$ that adherend's own strain. A ply is so held where it lies, at its feather edge too. Beside a side stated by one modulus, a stack keeps its whole layup's $`r`$.

**What fails first**, computed by `scarf_report`. The load is raised until the adhesive's largest shear strain reaches the one it fails at (its elastic limit where no plastic strain is stated), the laminate its strength or its first ply's, or the patch its own; the least load is the repair's. The load that brings a ply to its strength along the fibres stands beside a first ply that cracks along them.

**The length a load needs** is searched up from $`L = N / \tau_p`$, which no bond through the whole thickness can do better than, until the load is carried, and closed in on. Four more lengths are given: by the bond alone, by the bond within its elastic limit, and those from which a first ply, or a ply's fibres, fail before the bond. Where the laminate itself takes less than the load, no length helps and none is given.

**Temperature.** Each side has one free strain, its whole stack's $`(A^{-1} N^T)_1`$ or the one stated. The laminate's is that of the plies removed, so the same plies put back have $`m = 0`$.

**A longer scarf can carry less.** Where the two sides or their free strains differ, a yielded bond puts the strain $`\tau_p / K'`$ at a feather edge, and that grows with the length until the side there reaches its strength. The load can also fall with length in a short scarf that a mismatch governs. The answer says so and gives the length from which a side fails first.

**Balance.** A state is an answer only once the forces left over are at most a millionth of what the bond carries, so no bond through the whole thickness is given more than $`\tau_p L`$.

<!-- code: TaperLap, scarf_report -->

Checks: `engine/tests/test_scarf.py`, `engine/tests/test_taper_lap.py`. The scarf NASA CR-112238 prints for its Example 4, 3.780 in, is returned as 3.781 in, and its Example 6's stress, 56,700 psi, within 1 %; two like adherends are the closed form; many steps of Section 16's lap come to the scarf.

Not covered: the pull across the bond, of which the average $`(N/h) / (1 + N_s^2)`$ is given with $`N_s`$ the slope; the bending of a part-depth repair; each ply's own stress from the cure; cover plies; moisture; fatigue; plies that part; load that goes round a patch in a wide panel; buckling.

## 21. A laminate stated in values (`plies.py`)

An engineer states a laminate, or a strip of it, in a few values and asks for its stiffness, its strain, its plies' stress or the load its first ply fails at (ADR-0247). It is computed by `plies_report`, from Sections 1 to 7.

**The load** is a total force $`F`$ on a width $`w`$, so $`N_x = F/w`$; loads per unit width; stresses over the whole thickness, $`N = \bar\sigma h`$; or strains. One strain alone is a pull that gives it, free to contract: $`N_x = (\varepsilon_x - \varepsilon_x^T)/a_{11}`$ with $`a`$ the in-plane block of the inverted stiffness and $`\varepsilon^T`$ the free strain of the temperature change. Two or three strains hold the laminate flat to them.

**What is not stated.** The laminate is worked twice, with two different values in place of one that nobody stated, and a number is given only where the two agree. So the plies' stress under a stated stress needs no ply thickness, and a cross-ply's modulus no shear modulus. Where what is asked for moves, the value that moves it is asked for, as computed by `plies_left`.

A load that something fails at is the least of many ways to fail. The least can be a way that needs none of the missing value, alike in both workings, while another way is the least at the real one: glass is stiffer across its fibres, beside its modulus along them, than either value standing in. So such a load is given only where every stress it was picked from agrees too, or every strain over its limit for the maximum strain; no way to fail can then move under it.

A strength that is not stated and that a ply is loaded towards, by the load or by the cooling before it, leaves the load at most the one given (`at_most`): it can be said to fail, and never to hold. So does a hole in a strip whose width is not stated. In Tsai-Hill's cross term, and in the last load, a strength left out can lower the load as well as raise it, so there no load is given and the strength is asked for. Tsai-Wu takes all five strengths, and gives no load with one of them left out.

**A hole** of diameter $`d`$ in the strip. The average stress over the width left is $`\bar\sigma_n = \bar\sigma\,w/(w - d)`$, and a strength is checked with it. The stress at the hole's edge, over the one far from it, is that of a wide plate that acts as one material (Lekhnitskii), for a symmetric laminate with no shear coupling and a load along $`x`$ alone; for any other load no peak is given:

```math
K_T^\infty = 1 + \sqrt{2\left(\sqrt{E_x/E_y} - \nu_{xy}\right) + E_x/G_{xy}}, \qquad K_T = K_T^\infty\,\frac{2 + (1 - d/w)^3}{3\,(1 - d/w)}
```

The second is Heywood's correction for the strip's width, made for an isotropic strip. The plies' stress there is not worked.

**After the first ply.** A ply that has cracked along its fibres keeps $`E_1`$ and loses $`E_2`$, $`G_{12}`$ and $`\nu_{12}`$; one whose fibres have broken loses all of them. The load is put on the softened laminate again, from nought, each ply left is held to maximum stress, and so on until too few plies are left to hold it in every direction (a strain above 20 % at either outer face, since the middle of a bent laminate need not stretch). The largest load on the way is the last (`last`). It is an estimate: a cracked ply still carries some load between its cracks, and plies also part from each other.

<!-- code: plies_report, plies_left -->

Checks: `engine/tests/test_plies.py`. Single plies at an angle, cross-ply and angle-ply laminates are held to their closed forms, and every number to Sections 1 to 7 worked apart.

**A change of what is stated.** A layup of more or fewer plies keeps the ply's thickness. Another ply, by its name or by both its moduli, keeps nothing measured on the old one: its strengths, strains at failure and expansions are asked for again. A direction (in compression, in shear) is about the loads stated together with it and no others, and a load keeps its sign until it is stated again. While only pulls have been spoken of, a number above zero is a pull. After that, one stated with neither a minus nor a direction gives no strength until it is said which way it acts, and so does a load along $`y`$ beside a "compression" that is about the one along $`x`$. A direction that no load can take is refused. A load of nought is taken off, and if a push was spoken of and no load is left, the way a strength is wanted is asked for; a strain of nought holds the laminate and stays, and alone it asks for the size of the load.

Not covered: plies of different materials in one laminate, plates held at their edges, bending over supports, buckling, moisture, fatigue, free edges.

## Not modeled yet

- Moisture effects, and elastic properties that change with temperature
- Progressive ply failure with the load moved between cracks (Section 21 gives an estimate with cracked plies' stiffness taken off at once)
- Through-thickness and interlaminar stresses (the interlaminar shear is read from the plies' equilibrium in `fea/docs/theory.md` Section 8.6)
- Holes and other geometry that needs finite element analysis
- For a bonded lap: peel and bending where the lap is stepped, pushed, made of plies, on a doubler or a double one (Section 16); the bond's progressive failure, what its adherends carry after their first ply fails (Section 16)
- For a bolted joint: compression, the bending of a joint in single shear, bolts and adhesive sharing the load, yielding that evens the bolts' loads out, clearance, fatigue, bolt bending and pull-through (Section 19)
- For a patch repair: the load that flows around a repair or past the hole beside an external patch, a scarf in the page's repair (Section 20 works one by hand), flush patch plies of another thickness (Section 17); its slice is solved in `fea/` (ADR-0132), elastic and held flat, and what that leaves out is listed in `fea/docs/theory.md`
- Hashin failure criteria
- Ply drops in the stiffness: a change of layup is a step in the section, with no taper over the run-out; a drop's own stresses
- Buckling with clamped or free edges, of unsymmetric laminates, or after the critical load (postbuckling); transverse shear deformation in thick plates of plies without a core; the faces of a sandwich wrinkling on their core
- For a wing, in the beam: taper, sweep and twist; shear lag; ribs as load paths; the skin outside the two spars, beyond the caps; the walls' own bending stiffness and the core's in-plane stiffness; a skin's curve in its buckling; web buckling with the web's bending stress, and skin buckling under shear with compression; the deflection the core's transverse shear adds, the core's own strength (the finite element check's) and its faces' wrinkling; relief from the wing's own weight; flaps; flutter beyond two modes on one strip, and divergence and reversal of a swept or tapered wing
