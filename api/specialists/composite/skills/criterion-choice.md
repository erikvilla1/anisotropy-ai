---
name: criterion-choice
loads_when: the failure criteria give strength ratios more than 10 % apart, or name different plies
on: [criteria-differ]
---
The criteria are different models of one ply, not different answers to pick from. Maximum stress and maximum strain compare each stress
or strain with its own strength and name the mode; Tsai-Hill and Tsai-Wu let the stresses act together, so they read lower where a ply
carries two at once, and name no mode (read the mode from maximum stress on the same ply). Tsai-Wu also rests on an interaction term
that tests rarely measure. Give every criterion's ratio and ply, and take the lowest as the answer unless the engineer works to one
criterion; never choose the highest, and never say one is right. Say what makes them differ: two stresses together in the ply that
governs, or a compressive stress where tension and compression strengths differ.
Say: "By <criterion> R = <ratio> (ply <n>), by <criterion> R = <ratio> (ply <n>). They differ because <reason>. I take the lowest,
<ratio>, unless your program works to one criterion: which does it use?"
