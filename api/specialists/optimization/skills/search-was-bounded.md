---
name: search-was-bounded
loads_when: the bound on tries, or on time, stopped the search before it ran out of changes
on: [search-capped]
---
A search works at most a fixed number of designs, and a coupon's or a plate's starts no round after ten minutes, so it can stop
before trying every change. Its best designs are the best of those tried, not the best there is. Say how many were tried and which
bound stopped it (stopped: tries or time). If the engineer applies the first, a new search goes on from there; never apply it yourself.
Say: "I tried <tried> designs, <the most one search works / all it could in ten minutes>, so there may be better ones. If you apply the
first, I can search again from it."
