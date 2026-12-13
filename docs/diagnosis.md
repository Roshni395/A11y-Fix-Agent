# Why B and C scored lower: diagnosis

All 201 labelled images are finished by all three variants (gemini-3.5-flash-lite, temperature 0).
128 are judged by content; the other 73 are settled by the link rule. No extra model calls were
made for this: C's reasoning is replayed from the call cache. B was only asked for a role and
alt text, so it has no recorded reasoning.

## Findings

- **Ratings:** B and C's lower averages come from empty outputs. On the 14 rated images where all
  three wrote text, accuracy is A 4.50, B 4.57, C 4.36. This is a small sample (21 rated images).
- **Wrong "decorative":** 39 cases on 26 images. Of C's 21, 13 were decorative from the classify
  step and 8 were changed to decorative by the draft step. All 8 are Wikipedia images.
- **C unanswered:** 13 of 128. 12 were held by the nearby-text guardrail (10 over a proper or
  product name, 2 over an ordinary phrase) and 1 was over the 125-character limit.

Finished by all three: 201 of 201; judged by content: 128.

## Before and after the fixes (C and C2)

Changes in C2: the draft step keeps the role classify chose (where the link forces the role, a
different answer is sent back); page title, main heading, caption and the image's own link count
as the image's own names; a text over 125 characters is sent back once to be shortened. C2 ran on
all 201 images. Its classify calls are replayed from C's cache, so both start from the same roles.

| Split | Images | A | B | C (before) | C2 (after) | Unanswered C → C2 |
| --- | --- | --- | --- | --- | --- | --- |
| **Test**, judged by content | 65 | 69.2% | 73.8% | 63.1% | 73.8% | 6 → 2 |
| Test, all images | 100 | 52.0% | 80.0% | 75.0% | 83.0% | 7 → 2 |
| Dev, judged by content | 63 | 57.1% | 60.3% | 50.8% | 54.0% | 7 → 4 |
| Dev, all images | 101 | 40.6% | 65.3% | 66.3% | 70.3% | 9 → 4 |

Role accuracy counts an unanswered image as wrong. Read these with care:

- **Test is not unseen.** The bugs were found by looking at all 201 images, before the split.
  The sections below this one were written then and name images from both halves.
- **The halves are small.** One image is about 1.5 points, and every variant scores about 10
  points higher or more on test than on dev. The dev gain is 2 images net.
- **C2 does not beat B on images judged by content:** level on test, behind on dev.
- **Main heading has no effect here.** The saved gold pages do not include it; only live scans do.

### Dev only: what changed

- Wrong "decorative" on images judged by content went from 12 to 8. Four captioned Wikipedia
  photos now get a text that adds to the caption. The other 8 were already decorative at the
  classify step, which did not change.
- **A cost of keeping the role:** three chickenpox thumbnails on nhs.uk, labelled decorative, are
  now informative. Before, the draft step was correcting the classify step there.
- **Texts without their subject:** told not to repeat the caption, some drafts no longer say what
  is pictured ("Walking near the water among mangrove pneumatophores...").
- Unanswered: nearby-text holds went from 8 to 3. One image still fails on length: the shortened
  answer was rejected for another reason, and the last attempt was 238 characters.
- One of the images that moved from wrong to right was a Gemini 504 error in the C run, not a fix.

## a. Rated images (21 images, 21 ratings)

| Variant | Ratings | Empty: decorative | Empty: other | Non-empty | Accuracy (all) | Accuracy (non-empty) | Accuracy (decorative) | Usefulness (all) | Usefulness (non-empty) | Made-up (non-empty) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 21 | 0 | 0 | 21 | 4.48 | 4.48 | - | 4.38 | 4.38 | 0 |
| B | 21 | 4 | 0 | 17 | 3.90 | 4.59 | 1.00 | 3.81 | 4.47 | 0 |
| C | 21 | 7 | 0 | 14 | 3.29 | 4.36 | 1.14 | 3.14 | 4.14 | 0 |

Same images for all three (the 14 rated images where every variant wrote text):

| Variant | Accuracy | Usefulness |
| --- | --- | --- |
| A | 4.50 | 4.29 |
| B | 4.57 | 4.50 |
| C | 4.36 | 4.14 |

## b. Said decorative, label is not: 39 cases on 26 images

| Cases | Count |
| --- | --- |
| B and C both | 13 |
| B only | 5 |
| C only | 8 |

| Label | Images |
| --- | --- |
| informative | 23 |
| text-image | 3 |

| Site | Images |
| --- | --- |
| en.wikipedia.org | 12 |
| indiahandmade.com | 5 |
| nasa.gov | 2 |
| unicef.org | 2 |
| cmch-vellore.edu | 1 |
| nps.gov | 1 |
| akshayapatra.org | 1 |
| indianexpress.com | 1 |
| cam.ac.uk | 1 |

### 1. aa477138fdba1769 — akshayapatra.org — label: informative

- Page: https://www.akshayapatra.org/about-us
- A: informative: "Outline map of India with a location pin icon"
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: About The Akshaya Patra Foundation | Birth of TAPF
- nearest_heading: About Us
- surrounding_text: 16 States and 3 Union Territories
- in a link: no
- C classify step: **decorative**. The map graphic simply illustrates the geographic context for the surrounding text stating 16 States and 3 Union Territories.
- C draft step: **decorative**. The image is decorative because it purely illustrates the geographic context for the adjacent text.

<details><summary>HTML the models saw</summary>

```html
<img src="https://www.akshayapatra.org/includefiles/userfiles/images/countrymap24.png" style="border-radius:50%;">
```

</details>

### 2. e65e2f1db36e1a2b — cam.ac.uk — label: informative

- Page: https://www.cam.ac.uk/research/news/ai-tool-detects-all-confirmed-kidney-cancers-in-real-world-uk-cancer-screening-trial
- A: informative: "Medical illustration showing a bright orange tumor on a kidney within a blue outline of a human torso."
- B: informative (ok): "Medical illustration of a human torso showing kidneys, with a highlighted growth on one kidney."
- C: decorative (verified): ""
- page_title: AI tool detects all confirmed kidney cancers in real-world UK cancer screening trial | University of Cambridge
- nearest_heading: AI tool detects all confirmed kidney cancers in real-world UK cancer screening trial
- surrounding_text: An AI tool developed by researchers at the University of Cambridge correctly identified every case of kidney cancer from CT scans taken during a kidney cancer screening trial, opening up the potential to make kidney cancer screening practical on a large scale. Most early kidney cancers are silent, w
- in a link: no
- C classify step: **decorative**. The image is a stock illustration of a human body highlighting a kidney tumor, serving as a visual flourish alongside the article without conveying essential unique data.
- C draft step: **decorative**. The image is decorative as it acts as a visual flourish accompanying an article about kidney cancer screening.

<details><summary>HTML the models saw</summary>

```html
<img loading="eager" src="/sites/default/files/styles/content-885x432/public/2026-11/GettyImages-1607105182%20WEB.jpg.webp?h=8f9cfe54&amp;itok=m3OSr89v" width="885" height="432" typeof="foaf:Image" class="campl-scale-with-grid image-style-content-885x432">
```

</details>

### 3. 22328671642c7477 — cmch-vellore.edu — label: informative

- Page: https://www.cmch-vellore.edu/about-us/
- A: informative: "A large banner on a bridge reading "CMC Vellore celebrates 125 years 1900 - 2025" with a sketch of the hospital and an oxcart."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: CMC | About Us
- surrounding_text: Who we are Home > About Us Integrity Excellence Compassion Top-ranked educational, healthcare & research institute in India Primary, secondary, tertiary & quarternary services through hospitals across Vellore & Ranipet districts of Tamil Nadu & Chittoor district of Andhra Pradesh, serving over 34 la
- in a link: no
- C classify step: **decorative**. The banner image illustrates the About Us section with campus views and anniversary text, serving as a decorative header while the key institute details are already provided in the surrounding text.
- C draft step: **decorative**. The image is a decorative banner illustrating the About Us section and set alt to empty string.

<details><summary>HTML the models saw</summary>

```html
<img src="https://www.cmch-vellore.edu/wp-content/uploads/sites/14/2026/08/about-us-banner-image-2026.png" class="card-img img-fluid rounded-0 d-none d-md-block">
```

</details>

### 4. 28f5e27f5310b4f7 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "A tiger stands alert in tall grass among trees, looking toward the camera."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: Ecology and behaviour
- figcaption: A tigress in Bandhavgarh National Park
- surrounding_text: A tigress in Bandhavgarh National Park
- in a link: yes
- C classify step: **informative**. The image provides visual information of a tigress in its natural habitat, complementing the surrounding text.
- C draft step: **decorative**. The adjacent figcaption already fully describes the image content, making the image's role decorative.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Majestic_Queen.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/c/c8/Majestic_Queen.jpg/250px-Majestic_Queen.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/c/c8/Majestic_Queen.jpg/500px-Majestic_Queen.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5472" data-file-height="3648" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwAvg">
<a href="https://en.wikipedia.org/wiki/File:Majestic_Queen.jpg" class="mw-file-description" id="mwAvc"><img resource="https://en.wikipedia.org/wiki/File:Majestic_Queen.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/c/c8/Majestic_Queen.jpg/250px-Majestic_Queen.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/c/c8/Majestic_Queen.jpg/500px-Majestic_Queen.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5472" data-file-height="3648" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwAvg"></a>
```

</details>

### 5. 2ea6644e78fb62b1 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "A tiger walking through a dry, grassy area strewn with fallen leaves."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: Body weight and size
- figcaption: A tiger in Kanha National Park, Madhya Pradesh
- surrounding_text: A tiger in Kanha National Park, Madhya Pradesh
- in a link: yes
- C classify step: **informative**. The image provides a visual representation of a tiger in its natural habitat, adding relevant content that complements the surrounding text.
- C draft step: **decorative**. The image repeats the adjacent caption text, making it redundant and decorative.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Tiger_(India)_665.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/b/be/Tiger_%28India%29_665.jpg/250px-Tiger_%28India%29_665.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/b/be/Tiger_%28India%29_665.jpg/500px-Tiger_%28India%29_665.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5184" data-file-height="3456" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwlg">
<a href="https://en.wikipedia.org/wiki/File:Tiger_(India)_665.jpg" class="mw-file-description" id="mwlQ"><img resource="https://en.wikipedia.org/wiki/File:Tiger_(India)_665.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/b/be/Tiger_%28India%29_665.jpg/250px-Tiger_%28India%29_665.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/b/be/Tiger_%28India%29_665.jpg/500px-Tiger_%28India%29_665.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5184" data-file-height="3456" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwlg"></a>
```

</details>

### 6. 3c61aa0e5040d2d5 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Taj_Mahal
- A: informative: "A miniature painting depicting a noblewoman in traditional attire holding a flower, adorned with elaborate jewelry and a jeweled turban."
- B: decorative (ok): ""
- C: informative (verified): "Portrait of Mumtaz Mahal wearing ornate traditional attire and holding a flower"
- page_title: Taj Mahal - Wikipedia
- nearest_heading: Inspiration
- surrounding_text: Artistic depiction of Mumtaz Mahal
- in a link: yes
- C classify step: **informative**. The image provides visual information about Mumtaz Mahal that supplements the article text.
- C draft step: **informative**. The image provides an informative historical portrait complementing the surrounding text without repeating it.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Mumtaz_Mahal.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/2/2a/Mumtaz_Mahal.jpg/250px-Mumtaz_Mahal.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" data-file-width="647" data-file-height="850" data-file-type="bitmap" height="162" width="123" class="mw-file-element">
<a href="https://en.wikipedia.org/wiki/File:Mumtaz_Mahal.jpg" class="mw-file-description"><img resource="https://en.wikipedia.org/wiki/File:Mumtaz_Mahal.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/2/2a/Mumtaz_Mahal.jpg/250px-Mumtaz_Mahal.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" data-file-width="647" data-file-height="850" data-file-type="bitmap" height="162" width="123" class="mw-file-element"></a>
```

</details>

### 7. 44e41ecfc9c9a973 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "Two tigers in a dry, twiggy forest, one sitting and one standing."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: India
- figcaption: A tigress with her cub in Bandipur National Park
- surrounding_text: A tigress with her cub in Bandipur National Park
- in a link: yes
- C classify step: **informative**. The image provides visual content showing a tigress and her cub in their natural habitat, adding specific context not fully conveyed by the caption alone.
- C draft step: **decorative**. The image repeats information already stated in the adjacent figcaption, making it decorative.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:A_mother_and_cub....JPG" src="//thumb.wikimedia.org/wikipedia/commons/thumb/b/b7/A_mother_and_cub....JPG/250px-A_mother_and_cub....JPG?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/b/b7/A_mother_and_cub....JPG/500px-A_mother_and_cub....JPG?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="864" data-file-height="576" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwAXk">
<a href="https://en.wikipedia.org/wiki/File:A_mother_and_cub....JPG" class="mw-file-description" id="mwAXg"><img resource="https://en.wikipedia.org/wiki/File:A_mother_and_cub....JPG" src="//thumb.wikimedia.org/wikipedia/commons/thumb/b/b7/A_mother_and_cub....JPG/250px-A_mother_and_cub....JPG?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/b/b7/A_mother_and_cub....JPG/500px-A_mother_and_cub....JPG?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="864" data-file-height="576" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwAXk"></a>
```

</details>

### 8. 4a374bea0f006061 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Chandrayaan-3
- A: informative: "Close-up of a heavily cratered lunar surface showing the landing site marked with text."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Chandrayaan-3 - Wikipedia
- nearest_heading: Landing
- surrounding_text: Image of Chandrayaan-3 Lander as captured by OHRC camera aboard Chandrayaan-2 Orbiter
- in a link: yes
- C classify step: **informative**. The image provides a visual of the Chandrayaan-3 lander on the moon's surface, supplementing the surrounding text.
- C draft step: **decorative**. The surrounding text already repeats the image description, making this decorative.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp" src="//thumb.wikimedia.org/wikipedia/commons/thumb/0/00/Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp/120px-Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/0/00/Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp/250px-Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5410" data-file-height="3567" data-file-type="bitmap" height="79" width="120" class="mw-file-element" id="mwAjM">
<a href="https://en.wikipedia.org/wiki/File:Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp" class="mw-file-description" id="mwAjI"><img resource="https://en.wikipedia.org/wiki/File:Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp" src="//thumb.wikimedia.org/wikipedia/commons/thumb/0/00/Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp/120px-Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/0/00/Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp/250px-Image_of_Chandrayaan-3_Lander_captured_by_OHRC_camera_aboard_Chandrayaan-2_Orbiter.webp?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5410" data-file-height="3567" data-file-type="bitmap" height="79" width="120" class="mw-file-element" id="mwAjM"></a>
```

</details>

### 9. 57edea2346955027 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "Two tigers resting under shade, one standing and looking forward with mouth open, and the other lying down nearby."
- B: informative (ok): "Two Bengal tigers in an enclosure, one standing with its mouth open and the other lying down in the shade."
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: In captivity
- figcaption: Captive tigers at Indira Gandhi Zoological Park
- surrounding_text: Captive tigers at Indira Gandhi Zoological Park
- in a link: yes
- C classify step: **informative**. The image provides visual content showing captive tigers complementing the surrounding text and figcaption.
- C draft step: **decorative**. The image repeats information already provided by the adjacent figcaption, making it decorative.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park,_Visakhapatnam.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/4/42/Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg/250px-Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/4/42/Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg/500px-Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5184" data-file-height="3456" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwBNM">
<a href="https://en.wikipedia.org/wiki/File:Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park,_Visakhapatnam.jpg" class="mw-file-description" id="mwBNI"><img resource="https://en.wikipedia.org/wiki/File:Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park,_Visakhapatnam.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/4/42/Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg/250px-Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/4/42/Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg/500px-Great_Indian_Tiger_3_at_Indira_Gandhi_Zoological_Park%2C_Visakhapatnam.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="5184" data-file-height="3456" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwBNM"></a>
```

</details>

### 10. 73cebbc616538f82 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "A tiger lies on a muddy riverbank, looking towards the water."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: Ecology and behaviour
- figcaption: A tiger drinking from a pond in Mudumalai National Park
- surrounding_text: A tiger drinking from a pond in Mudumalai National Park
- in a link: yes
- C classify step: **informative**. The image provides visual information about a tiger drinking from a pond, which adds value to the article section even though there is a caption.
- C draft step: **decorative**. The image repeats the exact adjacent caption text and the link leads only to the image file itself, making it decorative.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/e/ee/Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg/250px-Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/e/ee/Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg/500px-Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="2099" data-file-height="1574" data-file-type="bitmap" height="187" width="250" class="mw-file-element" id="mwAwE">
<a href="https://en.wikipedia.org/wiki/File:Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg" class="mw-file-description" id="mwAwA"><img resource="https://en.wikipedia.org/wiki/File:Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/e/ee/Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg/250px-Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/e/ee/Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg/500px-Tiger_Drinking_Pond_Mudumalai_Mar21_DSC01310.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="2099" data-file-height="1574" data-file-type="bitmap" height="187" width="250" class="mw-file-element" id="mwAwE"></a>
```

</details>

### 11. 74fc073d77a62ff2 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Taj_Mahal
- A: informative: "Two ornate marble cenotaphs with inlaid patterns inside a stone room."
- B: decorative (ok): ""
- C: informative (verified): "Two intricately decorated marble sarcophagi inside a plain stone crypt room."
- page_title: Taj Mahal - Wikipedia
- nearest_heading: Interior
- surrounding_text: The actual sarcophagi of Mumtaz Mahal (right) and Shah Jahan (left) in the basement
- in a link: yes
- C classify step: **informative**. The image provides visual information of the actual sarcophagi in the crypt, supplementing the descriptive surrounding text.
- C draft step: **informative**. The image shows two ornate marble tombs inside a simple stone crypt, supplementing the surrounding text without repeating it.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Tombs-in-crypt.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/b/bf/Tombs-in-crypt.jpg/250px-Tombs-in-crypt.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/b/bf/Tombs-in-crypt.jpg/500px-Tombs-in-crypt.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="720" data-file-height="500" data-file-type="bitmap" height="120" width="173" class="mw-file-element">
<a href="https://en.wikipedia.org/wiki/File:Tombs-in-crypt.jpg" class="mw-file-description"><img resource="https://en.wikipedia.org/wiki/File:Tombs-in-crypt.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/b/bf/Tombs-in-crypt.jpg/250px-Tombs-in-crypt.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/b/bf/Tombs-in-crypt.jpg/500px-Tombs-in-crypt.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="720" data-file-height="500" data-file-type="bitmap" height="120" width="173" class="mw-file-element"></a>
```

</details>

### 12. 76bc1cb443bd19c4 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Kathakali
- A: informative: "Performers in elaborate traditional costumes and painted faces on a stage decorated with flowers and parasols."
- B: decorative (ok): ""
- C: informative (verified): "Performers in elaborate costumes and vibrant makeup on a stage with traditional umbrellas and floral decorations"
- page_title: Kathakali - Wikipedia
- nearest_heading: Songs and musical instruments
- figcaption: SreeRama Pattabhishekam Kathakali
- surrounding_text: SreeRama Pattabhishekam Kathakali
- in a link: yes
- C classify step: **informative**. The image provides visual information about a Kathakali performance, complementing the surrounding text and caption.
- C draft step: **informative**. The image is informative, depicting a Kathakali scene with performers in traditional attire without duplicating the caption text.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Sree_Rama_Pattabhishekam_Kathakali.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/d/da/Sree_Rama_Pattabhishekam_Kathakali.jpg/250px-Sree_Rama_Pattabhishekam_Kathakali.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/d/da/Sree_Rama_Pattabhishekam_Kathakali.jpg/500px-Sree_Rama_Pattabhishekam_Kathakali.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="2048" data-file-height="1070" data-file-type="bitmap" height="131" width="250" class="mw-file-element" id="mwAuU">
<a href="https://en.wikipedia.org/wiki/File:Sree_Rama_Pattabhishekam_Kathakali.jpg" class="mw-file-description" id="mwAuQ"><img resource="https://en.wikipedia.org/wiki/File:Sree_Rama_Pattabhishekam_Kathakali.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/d/da/Sree_Rama_Pattabhishekam_Kathakali.jpg/250px-Sree_Rama_Pattabhishekam_Kathakali.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/d/da/Sree_Rama_Pattabhishekam_Kathakali.jpg/500px-Sree_Rama_Pattabhishekam_Kathakali.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="2048" data-file-height="1070" data-file-type="bitmap" height="131" width="250" class="mw-file-element" id="mwAuU"></a>
```

</details>

### 13. ab57eac4929aa662 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "A tiger running through tall grass in pursuit of a warthog."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: Hunting and diet
- figcaption: Tiger chasing a wild boar in Tadoba Andhari Tiger Reserve
- surrounding_text: Tiger chasing a wild boar in Tadoba Andhari Tiger Reserve
- in a link: yes
- C classify step: **informative**. The image provides visual content showing a tiger chasing a wild boar, which illustrates hunting behavior discussed in the text.
- C draft step: **decorative**. The adjacent figcaption already describes the image fully, making it decorative per guidelines.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Tiger_chasing_a_wild_Pig.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/2/2f/Tiger_chasing_a_wild_Pig.jpg/250px-Tiger_chasing_a_wild_Pig.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/2/2f/Tiger_chasing_a_wild_Pig.jpg/500px-Tiger_chasing_a_wild_Pig.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="1850" data-file-height="1233" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwA1c">
<a href="https://en.wikipedia.org/wiki/File:Tiger_chasing_a_wild_Pig.jpg" class="mw-file-description" id="mwA1Y"><img resource="https://en.wikipedia.org/wiki/File:Tiger_chasing_a_wild_Pig.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/2/2f/Tiger_chasing_a_wild_Pig.jpg/250px-Tiger_chasing_a_wild_Pig.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/2/2f/Tiger_chasing_a_wild_Pig.jpg/500px-Tiger_chasing_a_wild_Pig.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="1850" data-file-height="1233" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwA1c"></a>
```

</details>

### 14. d022f9aa766ce721 — en.wikipedia.org — label: informative

- Page: https://en.wikipedia.org/wiki/Bengal_tiger
- A: informative: "A tiger walking along a muddy riverbank amidst mangrove roots."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Bengal tiger - Wikipedia
- nearest_heading: India
- figcaption: A tiger in Sundarban National Park
- surrounding_text: A tiger in Sundarban National Park
- in a link: yes
- C classify step: **informative**. The image provides a visual representation of a Bengal tiger in Sundarban National Park, adding important context beyond the adjacent text.
- C draft step: **decorative**. The adjacent text already describes the image, so it is decorative to avoid redundancy.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Sundarban_Tiger.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/2/23/Sundarban_Tiger.jpg/250px-Sundarban_Tiger.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/2/23/Sundarban_Tiger.jpg/500px-Sundarban_Tiger.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="1600" data-file-height="1067" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwAXU">
<a href="https://en.wikipedia.org/wiki/File:Sundarban_Tiger.jpg" class="mw-file-description" id="mwAXQ"><img resource="https://en.wikipedia.org/wiki/File:Sundarban_Tiger.jpg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/2/23/Sundarban_Tiger.jpg/250px-Sundarban_Tiger.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/2/23/Sundarban_Tiger.jpg/500px-Sundarban_Tiger.jpg?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="1600" data-file-height="1067" data-file-type="bitmap" height="167" width="250" class="mw-file-element" id="mwAXU"></a>
```

</details>

### 15. e058e273a9c7d798 — en.wikipedia.org — label: text-image

- Page: https://en.wikipedia.org/wiki/Taj_Mahal
- A: text-image: "الله"
- B: informative (ok): "Arabic calligraphy of the word Allah in green"
- C: decorative (verified): ""
- page_title: Taj Mahal - Wikipedia
- nearest_heading: See also
- surrounding_text: India portal Islam portal Architecture portal
- in a link: no
- C classify step: **decorative**. This small icon serves as a visual flourish next to the Islam portal link.
- C draft step: **decorative**. The image is decorative as it serves as a visual flourish next to the Islam portal link.

<details><summary>HTML the models saw</summary>

```html
<img resource="https://en.wikipedia.org/wiki/File:Allah-green.svg" src="//thumb.wikimedia.org/wikipedia/commons/thumb/4/4e/Allah-green.svg/40px-Allah-green.svg.png?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail" decoding="async" loading="lazy" srcset="//thumb.wikimedia.org/wikipedia/commons/thumb/4/4e/Allah-green.svg/60px-Allah-green.svg.png?utm_source=en.wikipedia.org&amp;utm_campaign=parser&amp;utm_content=thumbnail 2x" data-file-width="206" data-file-height="215" data-file-type="drawing" height="28" width="27" class="mw-file-element">
```

</details>

### 16. 46a0984f2b97705a — indiahandmade.com — label: informative

- Page: https://indiahandmade.com/about-us
- A: informative: "A man operating a traditional handloom with colorful threads stretched across it."
- B: informative (ok): "An artisan working at a traditional handloom with colorful threads."
- C: decorative (verified): ""
- page_title: Indiahandmade - Traditional Handicrafts of India | Best Handicrafts in India
- nearest_heading: About IndiaHandmade
- surrounding_text: About IndiaHandmade Indiahandmade, thoughtfully designed and developed by Digital India Corporation, is an initiative by the Ministry of Textiles, Government of India, to showcase the work of rural artisans & weavers. The e-commerce platform aims to bring some of India’s ancient and traditional craf
- in a link: no
- C classify step: **decorative**. The image shows a weaver working on a loom, which visually supports the 'About IndiaHandmade' section about artisans and weavers without adding unique information not implied by the text.
- C draft step: **decorative**. The image is decorative as it supports the 'About IndiaHandmade' section without conveying essential unique information.

<details><summary>HTML the models saw</summary>

```html
<img src="https://img.indiahandmade.com/wysiwyg/about-1.png" loading="lazy" style="font-size: 14px;">
```

</details>

### 17. 7ea3ee895aa475e2 — indiahandmade.com — label: informative

- Page: https://indiahandmade.com/about-us
- A: informative: "Six-panel collage showing weavers working on looms and displaying handcrafted colorful silk sarees with intricate embroidery."
- B: informative (ok): "Collage of artisans working on handlooms and displaying embroidered traditional fabrics."
- C: decorative (verified): ""
- page_title: Indiahandmade - Traditional Handicrafts of India | Best Handicrafts in India
- nearest_heading: About IndiaHandmade
- surrounding_text: About IndiaHandmade Indiahandmade, thoughtfully designed and developed by Digital India Corporation, is an initiative by the Ministry of Textiles, Government of India, to showcase the work of rural artisans & weavers. The e-commerce platform aims to bring some of India’s ancient and traditional craf
- in a link: no
- C classify step: **decorative**. The image shows a collage of artisans and traditional textiles on an about page, serving as a visual flourish that illustrates the platform's general theme.
- C draft step: **decorative**. The image is a decorative collage of artisans and traditional textiles repeating the theme of the surrounding text.

<details><summary>HTML the models saw</summary>

```html
<img src="https://img.indiahandmade.com/wysiwyg/about-2.png" loading="lazy" style="font-size: 14px;">
```

</details>

### 18. 826b2aa2a47c3f9e — indiahandmade.com — label: informative

- Page: https://indiahandmade.com/about-us
- A: informative: "Quality guarantee badge icon"
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Indiahandmade - Traditional Handicrafts of India | Best Handicrafts in India
- nearest_heading: HUM HAI BHARAT KE BUNKER
- surrounding_text: Free Shipping 100% Purchase Protection Secure Payment Assured Quality Handcrafted Products Best Price Promise
- in a link: no
- C classify step: **decorative**. The icon is purely a visual flourish accompanying the adjacent text 'Assured Quality'.
- C draft step: **decorative**. The image is a decorative icon accompanying the adjacent text 'Assured Quality'.

<details><summary>HTML the models saw</summary>

```html
<img src="https://www.indiahandmade.com/static/version1796639389/frontend/ESHILP/theme/en_US/images/quality.png" style="font-size: 14px;">
```

</details>

### 19. 851e81d63e45db98 — indiahandmade.com — label: informative

- Page: https://indiahandmade.com/about-us
- A: informative: "Laptop with an open padlock and checkmark on the screen."
- B: informative (ok): "Open padlock on a laptop screen with a checkmark symbol"
- C: decorative (verified): ""
- page_title: Indiahandmade - Traditional Handicrafts of India | Best Handicrafts in India
- nearest_heading: Our USPs
- surrounding_text: Unique Handcrafted Products Community-Driven Marketplace Niche Sellers, Niche Buyers No Commission | No Shipping Fee Directly From The Hands Of Artisans PAN-India Recognition Of Sellers Easy Returns & Customer Support Safe & Secure Payments A Govt. Of India Initiative
- in a link: no
- C classify step: **decorative**. The image is an icon representing safe and secure payments, repeating the concept already stated in the adjacent text.
- C draft step: **decorative**. The image is decorative and adjacent text already conveys safe and secure payments.

<details><summary>HTML the models saw</summary>

```html
<img src="https://img.indiahandmade.com/wysiwyg/usp-8.svg" style="font-size: 14px;">
```

</details>

### 20. a9a31098f2ceb96f — indiahandmade.com — label: informative

- Page: https://indiahandmade.com/about-us
- A: informative: "An orange hand holding a spool of thread with a heart-shaped pick and a tag."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Indiahandmade - Traditional Handicrafts of India | Best Handicrafts in India
- nearest_heading: Our USPs
- surrounding_text: Unique Handcrafted Products Community-Driven Marketplace Niche Sellers, Niche Buyers No Commission | No Shipping Fee Directly From The Hands Of Artisans PAN-India Recognition Of Sellers Easy Returns & Customer Support Safe & Secure Payments A Govt. Of India Initiative
- in a link: no
- C classify step: **decorative**. This icon illustrates a USP point alongside nearby text and acts as a visual flourish without adding independent data.
- C draft step: **decorative**. The image is an icon illustrating a USP point alongside surrounding text, serving as a decorative visual flourish.

<details><summary>HTML the models saw</summary>

```html
<img src="https://img.indiahandmade.com/wysiwyg/usp-1.svg" style="font-size: 14px;">
```

</details>

### 21. c2e6144c18533f50 — indianexpress.com — label: text-image

- Page: https://indianexpress.com/article/explained/copper-price-volatility-ai-tariffs-supply-shortage-10994486/
- A: informative: "Large industrial spools of coiled copper wire stored in a factory."
- B: informative (ok): "Coils of copper wire stored in a warehouse."
- C: decorative (verified): ""
- page_title: Copper prices: How AI bets, US tariffs and supply shortages drive swings | Explained News - The Indian Express
- nearest_heading: The recent volatility comes after a year of strong gains for the red metal, with March being an exception, when prices fell below the $12,000 mark.
- surrounding_text: Traders have been stockpiling copper in the US ahead of a proposed 15% tariff on refined copper imports from January 2027. (Reuters/File)
- in a link: no
- C classify step: **decorative**. The image shows a standard news article header photo of copper coils with a branding watermark, serving as visual context for the surrounding text about copper demand and tariffs.
- C draft step: **decorative**. The image is a decorative header photo repeating context already provided by surrounding text.

<details><summary>HTML the models saw</summary>

```html
<img decoding="async" src="https://images.indianexpress.com/2026/12/copper-demand.jpg?w=1024" width="650" height="366">
```

</details>

### 22. 3293c119b0ed7e67 — nasa.gov — label: informative

- Page: https://www.nasa.gov/mission/artemis-ii/
- A: informative: "Four astronauts in orange flight suits and helmets stand in profile against a dark background with the moon overhead."
- B: decorative (ok): ""
- C: informative (needs_review): "Four crew members in orange spacesuits and black helmets against the background of the Moon."
- page_title: Artemis II: NASA’s First Crewed Lunar Flyby in 50 Years - NASA
- nearest_heading: Our Artemis II Crew
- surrounding_text: Our Artemis II Crew Meet the astronauts who ventured around the Moon on Artemis II, the first crewed flight aboard NASA’s human deep space capabilities, paving the way for future lunar surface missions. Forging New Frontiers about Our Artemis II Crew
- in a link: no
- C classify step: **informative**. The image shows the four Artemis II crew members in their spacesuits with the moon behind them, adding essential visual information to the surrounding text which introduces them.
- C draft step: **informative**. The image shows four astronauts in spacesuits with the Moon in the background, which is essential context for the heading.

<details><summary>HTML the models saw</summary>

```html
<img decoding="async" width="1242" height="1920" src="https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?w=1242" class="attachment-2048x2048 size-2048x2048" style="transform: scale(1); transform-origin: 18% 51%; object-position: 18% 51%; object-fit: cover;" block_context="nasa-block" loading="lazy" srcset="https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg 1242w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=194,300 194w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=768,1187 768w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=662,1024 662w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=994,1536 994w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=259,400 259w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=388,600 388w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=582,900 582w, https://www.nasa.gov/wp-content/uploads/2023/02/artemisiicrewposterorig-notext-01.jpg?resize=776,1200 776w" sizes="auto, (max-width: 1242px) 100vw, 1242px">
```

</details>

### 23. e03e455100c08359 — nasa.gov — label: text-image

- Page: https://www.nasa.gov/mission/artemis-ii/
- A: text-image: "NASA logo"
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Artemis II: NASA’s First Crewed Lunar Flyby in 50 Years - NASA
- nearest_heading: Discover More
- surrounding_text: National Aeronautics and Space Administration NASA explores the unknown in air and space, innovates for the benefit of humanity, and inspires the world through discovery. About NASA's Mission Join Us Home News & Events Multimedia NASA+ Missions Humans in Space Earth The Solar System The Universe Sci
- in a link: no
- C classify step: **decorative**. The NASA logo repeats information already present in the adjacent text and serves as a brand flourish.
- C draft step: **decorative**. The image is decorative because it repeats the brand name already present in the adjacent text.

<details><summary>HTML the models saw</summary>

```html
<img fetchpriority="low" width="63.99" height="53.94" class="width-8 margin-bottom-2" src="https://www.nasa.gov/wp-content/themes/nasa/assets/images/nasa-logo@2x.png" srcset="https://www.nasa.gov/wp-content/themes/nasa/assets/images/nasa-logo.svg">
```

</details>

### 24. 5a2ac219e5552630 — nps.gov — label: informative

- Page: https://www.nps.gov/yell/learn/nature/wildlife.htm
- A: informative: "Three smartphones displaying a park exploration mobile app interface."
- B: decorative (ok): ""
- C: decorative (verified): ""
- page_title: Wildlife - Yellowstone National Park (U.S. National Park Service)
- nearest_heading: STAY CONNECTED
- surrounding_text: Experience Your America. Download the NPS app to navigate the parks on the go.
- in a link: no
- C classify step: **decorative**. The image illustrates the NPS app mentioned in the surrounding text as a visual decoration for the footer app promotion.
- C draft step: **decorative**. The image is a decorative footer app promotion showing the NPS app, with adjacent text explaining its purpose.

<details><summary>HTML the models saw</summary>

```html
<img class="GlobalFooter-AppPromo__Image" loading="lazy" src="/common/commonspot/templates/assets/images/app-promo/app-promo-phones.png" srcset="/common/commonspot/templates/assets/images/app-promo/app-promo-phones.png?format=webp 1x, /common/commonspot/templates/assets/images/app-promo/app-promo-phones@2x.png?format=webp 2x" width="628" height="463">
```

</details>

### 25. 7b30dd4ae11627d0 — unicef.org — label: informative

- Page: https://www.unicef.org/india/what-we-do/education
- A: informative: "A smiling schoolgirl holding up a Unicef booklet about hygiene."
- B: decorative (ok): ""
- C: informative (needs_review): "Students participating in the menstrual hygiene management programme holding informational booklets."
- page_title: Quality Education for Every Child in India: UNICEF India
- nearest_heading: The solution
- figcaption: UNICEF/UN0269637/Hajra Girls taking part in the menstrual hygiene management (MHM) programme in their school in western Indian state of Gujarat.
- surrounding_text: UNICEF/UN0269637/Hajra Girls taking part in the menstrual hygiene management (MHM) programme in their school in western Indian state of Gujarat.
- in a link: no
- C classify step: **informative**. The image shows girls participating in a menstrual hygiene management programme, adding specific visual context that complements the text.
- C draft step: **informative**. The image provides informative context of girls holding booklets during the MHM programme, complementing the adjacent caption without repeating all details.

<details><summary>HTML the models saw</summary>

```html
<img loading="lazy" width="1140" height="760" src="/india/sites/unicef.org.india/files/styles/media_large_image/public/UN0269637.jpg.webp?itok=iWisNV8h">
```

</details>

### 26. 7fd9a1f716a1b804 — unicef.org — label: informative

- Page: https://www.unicef.org/india/what-we-do/education
- A: informative: "A group of happy school children smiling together in a classroom, with one child sitting in a wheelchair."
- B: informative (ok): "Smiling students in uniform inside a classroom with a blackboard in the background."
- C: decorative (verified): ""
- page_title: Quality Education for Every Child in India: UNICEF India
- nearest_heading: Education
- figcaption: UNICEF/UN0272155/Singh
- surrounding_text: Programme Education UNICEF is committed to ensuring all children in India have access to inclusive and equitable quality education. UNICEF/UN0272155/Singh
- in a link: no
- C classify step: **decorative**. The hero image illustrates the education theme of the page with smiling children in a classroom, adding emotional context rather than specific data.
- C draft step: **decorative**. The image is decorative as it illustrates the education theme without providing unique data not covered by surrounding text.

<details><summary>HTML the models saw</summary>

```html
<img loading="lazy" width="1440" height="960" src="/india/sites/unicef.org.india/files/styles/hero_desktop/public/UN0272155.jpg.webp?itok=v1FuK_VQ">
```

</details>

C decorative but labelled otherwise: 21 images. Already decorative at the classify step: 13. Changed to decorative by the draft step: 8 (8 of them Wikipedia, 7 with a figcaption).

## c. C unanswered: 13 of 128 content-judged images (16 of 201 overall)

| Reason | Images |
| --- | --- |
| held for review: nearby_text | 12 |
| failed after 3 attempts: guardrail: alt is 140 characters; the limit is 125. | 1 |

| Image | Site | Label | C role | C text | Why |
| --- | --- | --- | --- | --- | --- |
| 3293c119b0ed7e67 | nasa.gov | informative | informative | Four crew members in orange spacesuits and black helmets against the background of the Moon. | "Moon" comes only from nearby text; not applied. |
| 3410216c7d149193 | en.wikipedia.org | informative | informative | Langmuir Probe instrument with a rounded metallic head on a stem | "Langmuir" comes only from nearby text; not applied. |
| 370b799747cdb969 | cmch-vellore.edu | informative | complex | Chart of CMC Vellore staff: 14214 total, 4716 nurses, 4261 support, 2623 doctors, 2614 teaching and technical staff, 8538 female, 5676 male. | alt is 140 characters; the limit is 125. |
| 47a4bad7344e15d2 | unicef.org | informative | informative | Attendees gathered for the global conference on children and adolescents' mental health and suicide prevention | "on children and adolescents" comes only from nearby text; not applied. |
| 5746145f737753a8 | sinfullyspicy.com | decorative | informative | Portrait of author Tanvi Srivastava | "Tanvi" comes only from nearby text; not applied. |
| 6971eb6a961091d7 | en.wikipedia.org | complex | informative | Laser-Induced Breakdown Spectroscope payload instrument | "Laser" comes only from nearby text; not applied. |
| 738dfbf88bb9c952 | akshayapatra.org | text-image | informative | QR code for The Akshaya Patra Foundation with UPI ID Akshayapatra@kotak | "the akshaya patra foundation" comes only from nearby text; not applied. |
| 7b04b783b806e8fb | en.wikipedia.org | complex | complex | Map showing the location of Taj Mahal in Agra | "Agra" comes only from nearby text; not applied. |
| 7b30dd4ae11627d0 | unicef.org | informative | informative | Students participating in the menstrual hygiene management programme holding informational booklets. | "in the menstrual hygiene" comes only from nearby text; not applied. |
| b20fd5982dad5a47 | nasa.gov | informative | informative | Astronaut inspecting the Artemis II spacecraft heat shield | "Artemis" comes only from nearby text; not applied. |
| d7a5515770dea7bd | nasa.gov | informative | informative | Artemis II spacecraft in the ocean surrounded by recovery boats | "Artemis" comes only from nearby text; not applied. |
| df5da9bdd07bf9e5 | en.wikipedia.org | informative | complex | Distribution map showing the range of the Bengal tiger in red across India, Nepal, Bhutan, Bangladesh, and China | "Bengal" comes only from nearby text; not applied. |
| e093c1cdaeba128e | wwfindia.org | informative | informative | Terracotta silt traps installed in the Sundarbans delta to aid conservation. | "Sundarbans" comes only from nearby text; not applied. |

