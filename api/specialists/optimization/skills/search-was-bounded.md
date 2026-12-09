---
name: search-was-bounded
loads_when: the bound on tries stopped the search before it ran out of changes
on: [search-capped]
---
A search works at most a fixed number of designs, so it can stop before trying every change. Its best designs are the best of those
tried, not the best there is. Say how many were tried and that the bound stopped it. If the engineer applies the first design, a new
search goes on from there; never apply it yourself.
Say: "I tried <tried> designs, the most one search works, so there may be better ones. If you apply the first, I can search again from
it."
