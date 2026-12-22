# Episode 1 — Deterministic, Random and Probabilistic

> YouTube series: *Agentic Coding Experience*
> Runtime: ~5–6 minutes. Visuals in Excalidraw; drawing cues are marked in *italics*.

---

As-salamu Alaikum,

Welcome to the first episode of *Agentic Coding Experience*. This isn't a typical tutorial. I'm sharing what I've learned using AI to write code, mistakes included.

Before we write any code with AI, we need to understand one thing. Our compiler has never surprised us. AI surprises us every day. Why? The answer starts with three words: **deterministic**, **random** and **probabilistic**.

## Deterministic

What is the output of this pseudo code?

```
int a = 2 + 2;
print(a);
```

It prints 4. Run it again: 4. Run it a thousand times: 4, every time.

That's **determinism**: the same input always gives the same output. It's the mental model we rely on to write reliable code.

## Random

Here's another piece of pseudo code:

```
int a = random(1, 100);
print(a);
```

Excuse the simplicity. Also, computers can't actually generate true randomness, but let's ignore that for today.

If we run this code several times, we get a different number each time, and there's no way to predict the next one.

Determinism and randomness are easy for us. We work with both all the time.

## Probability

Probability is different. Many people, including me, struggle with it. The good news is that we don't need a deep understanding. An intuitive picture is enough.

If we flip a coin, will it land heads or tails? We can't say. But we know each side has a fifty percent chance.

Now imagine a bag with three balls: one red, one blue and one green. If we draw a ball without looking, the chance of getting any particular colour is one in three.

Notice that in both examples, every outcome has the same chance. **That's random.**

Now let's put one more red ball in the bag. *(Excalidraw: add the second red ball to the bag)* The bag has two red balls, one blue and one green. If we draw again, two out of four balls are red, so half the time we'll get red. Red is now more likely than blue or green.

What if there were a thousand red balls? Almost every draw would be red.

**When some outcomes are more likely than others, that's probability.** The more of something there is, the more likely it is to be picked.

Here's another example. Fill in the blank:

> We eat ___.

Most of us would say *rice*. That makes sense, because rice is our staple food.

Now give the same sentence to someone from France or Germany. We can be fairly sure the answer won't be rice. Most likely, it will be *bread*.

Same blank, different answer. What changed? The **context**: who is answering, and where they come from.

So we have two ideas:

1. **The more of something there is, the more likely it is to be picked.**
2. **The same question can have different likely answers depending on the context.**

Keep these two ideas in mind. An LLM works on exactly these two ideas, and the second one is how we'll learn to steer it.

## What does this have to do with coding?

For decades, we've written code in a language like C, and the compiler has turned it into assembly. Same code in, same assembly out, every time. That's determinism, and it's why we trust our tools.

*(Excalidraw: You → C code → Compiler → Assembly)*

Today, we're moving one layer up. We describe what we want, and an LLM writes the C for us.

*(Excalidraw: add Prompt → LLM in front of the C code)*

```
Yesterday:   You ──► C code ──► Compiler ──► Assembly
                     (deterministic: same code, same output, always)

Today:       You ──► Prompt ──► LLM ──► C code ──► Compiler ──► Assembly
                               (probabilistic)     (deterministic)
```

The compiler is still deterministic. But the step from our words to the code is probabilistic, just like the bag of balls, just like "We eat ___".

So we now have a deterministic machine sitting under a probabilistic one. How do we build reliable software on top of that? That's what this series is about.

In the next episode, we'll look at *why* an LLM is probabilistic in the first place.

See you there. Allah Hafez.

---

## Scenes

Visuals live in [`episode-01-scenes.excalidraw`](episode-01-scenes.excalidraw). Open it at excalidraw.com (menu → Open) or in the VS Code Excalidraw extension. There is one frame per beat, laid out left to right:

1. Deterministic · 2. Random · 3. Coin flip · 4. Bag: equal chances · 5. Bag: one more red · 6. A thousand red · 7. We eat ___ · 8. Two ideas · 9. Yesterday vs today

In frame 4, the spare red ball sits outside the bag. Drag it in live when you say "let's put one more red ball in the bag".

Coin images: US Mint, public domain, via Wikimedia Commons. Heads is [2006 Quarter Proof](https://commons.wikimedia.org/wiki/File:2006_Quarter_Proof.png) and tails is the [2006 Nevada quarter reverse](https://commons.wikimedia.org/wiki/File:Nevada_quarter,_reverse_side,_2006.jpg).
