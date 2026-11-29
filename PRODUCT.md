# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

People who are interested in digital crafting and are deciding whether to attend Craftr. They range from beginners who want to try a cutting machine for the first time to experienced makers who want new techniques. They visit to find out what the event is, browse the three event days and their classes, and then register an account to enrol on classes. Returning users log in to see and change their enrolments and profile.

## Product Purpose

Craftr (pronounced "Crafter") is a fictional, annual, online three-day event about digital crafting. The website is the central hub for the event: it explains the event, lists each day and its classes, shows class details (times, difficulty, instructor), and lets visitors register, enrol on classes and withdraw from them. Success means a visitor understands the event quickly, finds a class that suits their skill level, and enrols without friction.

## Positioning

An event, not a shop or a course library: classes belong to specific days and times, each led by a named instructor and graded by difficulty. Digital crafting is the fusion of technology with hand-making: cutting machines (Cricut, Silhouette), laser cutters (Glowforge), 3D modelling and printing, vinyl and decals, fabric and embroidery, paper and card.

## Operating Context

- Django 5.2 site with server-rendered templates and its own CSS design system (Bootstrap and Font Awesome were removed in the redesign). Deployed to AWS EC2; uploaded images are on S3 through CloudFront.
- Pages: home, diary (event days), class details (enrol/withdraw), FAQ, contact form, login, register, account (enrolments and profile, update profile), 404 and 500.
- User feedback goes through Django messages, shown as toasts.
- User-facing text is British English (enrolment, Enrol).

## Capabilities and Constraints

- All pages are in scope for the redesign.
- All existing content must stay. Suggested improvements to the copy are welcome but must be proposed, not applied silently.
- The site must add: a sitemap.xml, a Google Analytics tag that loads only after cookie consent, a cookie consent banner, and a privacy policy page. HTML, CSS and JavaScript stay in separate files.
- No social media links. Craftr has no social accounts.
- The current visual identity (colours, logo, fonts) is not binding and can be replaced.
- The site is not related to Doubleslash Studio and must not mention it.
- Google Analytics: reuse the dominicfrancis.co.uk property (property ID 545678722). Measurement ID: `G-KQEX5744PM`.

## Brand Commitments

- Name: Craftr. The event dates stay as 21 to 23 April 2025, because this is an example site.
- Voice: friendly, welcoming to beginners and experts ("let's get crafting!").

## Evidence on Hand

- Six workshop photographs in `craftr/static/craftr/images/workshop-*.webp`, page background images, the current logo `craftr-logo.webp`, and placeholder images for classes, instructors and profiles.
- Event days, classes and instructors come from the database (admin-managed). There are no testimonials, attendance figures or press. Do not invent them.

## Product Principles

1. Get a visitor from "what is this?" to a class that suits them in as few steps as possible.
2. Make the structure of the event (day, time, difficulty, instructor) obvious at a glance.
3. Welcome beginners as clearly as experts.
4. Keep enrolment and withdrawal clear and reversible, with visible feedback.

## Accessibility & Inclusion

Target WCAG 2.2 AA: keyboard access, visible focus, sufficient contrast, and meaningful alternative text on every image.
