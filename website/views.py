from django.shortcuts import render


PAGE_CONTENT = {
    'about': {
        'title': 'About',
        'eyebrow': 'About PyData Kampala',
        'heading': 'A welcoming home for data and Python in Kampala.',
        'intro': 'PyData Kampala brings together people who work with or are curious about data, Python, and open source.',
        'section_label': 'Our approach',
        'section_heading': 'A community shaped by sharing.',
        'sections': [
            {
                'title': 'Open to every level',
                'description': 'Whether you are taking your first steps or have years of experience, your questions and perspective belong here.',
            },
            {
                'title': 'Learn by sharing',
                'description': 'Talks, discussion, and practical knowledge help turn individual experience into community learning.',
            },
            {
                'title': 'Rooted in Kampala',
                'description': 'We make space for local experiences and ideas across Uganda’s data and technology community.',
            },
        ],
        'callout_heading': 'Curious about the people who make up this community?',
        'action_label': 'Meet the community',
        'action_route': 'community',
    },
    'community': {
        'title': 'Community',
        'eyebrow': 'People make PyData',
        'heading': 'A community grows when everyone can contribute.',
        'intro': 'Students, practitioners, researchers, and curious learners come together around Python, data, and open-source ideas.',
        'section_label': 'A place for you',
        'section_heading': 'Different backgrounds. Shared curiosity.',
        'sections': [
            {
                'title': 'Learners',
                'description': 'Build confidence, ask questions, and learn alongside people at different stages of their journey.',
            },
            {
                'title': 'Practitioners',
                'description': 'Share techniques, lessons, and challenges from your work with data and software.',
            },
            {
                'title': 'Open-source contributors',
                'description': 'Explore collaborative ways to improve tools, share knowledge, and support the wider ecosystem.',
            },
        ],
        'callout_heading': 'Bring your curiosity and find your place here.',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'events': {
        'title': 'Events',
        'eyebrow': 'Meet, learn, contribute',
        'heading': 'Good things happen when we get together.',
        'intro': 'PyData Kampala events are a way to exchange ideas, learn from one another, and connect with people working across data and Python.',
        'section_label': 'Ways to take part',
        'section_heading': 'Make the next gathering yours.',
        'sections': [
            {
                'title': 'Join the conversation',
                'description': 'Come ready to listen, ask questions, and connect with others who are exploring similar topics.',
            },
            {
                'title': 'Share an idea',
                'description': 'A lesson learned, a project in progress, or a question can all start a useful community discussion.',
            },
            {
                'title': 'Help shape events',
                'description': 'Suggest topics and formats that make community gatherings more useful and welcoming.',
            },
        ],
        'callout_heading': 'Have an idea for a talk or activity?',
        'action_label': 'Get involved',
        'action_route': 'join',
    },
    'resources': {
        'title': 'Explore PyData',
        'eyebrow': 'Explore the ecosystem',
        'heading': 'Tools and ideas are better when knowledge is shared.',
        'intro': 'PyData connects people exploring Python, data science, and open-source software across the data journey.',
        'section_label': 'Topics we explore',
        'section_heading': 'A broad toolkit for working with data.',
        'sections': [
            {
                'title': 'Python',
                'description': 'Explore the language and workflows used to analyze data, automate tasks, and build useful tools.',
            },
            {
                'title': 'Data science',
                'description': 'Share approaches for understanding data, testing ideas, and communicating findings.',
            },
            {
                'title': 'Open source',
                'description': 'Learn from open tools and take part in the collaborative work that makes them possible.',
            },
        ],
        'callout_heading': 'Want to explore these topics with others?',
        'action_label': 'See events',
        'action_route': 'events',
    },
    'join': {
        'title': 'Get involved',
        'eyebrow': 'Your next step',
        'heading': 'Bring your curiosity. Help shape the community.',
        'intro': 'There are many ways to take part in PyData Kampala, whether you are ready to share an idea or simply want to learn.',
        'section_label': 'Start where you are',
        'section_heading': 'A few ways to get involved.',
        'sections': [
            {
                'title': 'Attend and participate',
                'description': 'Join a gathering, meet other members, and contribute questions or ideas to the conversation.',
            },
            {
                'title': 'Share what you know',
                'description': 'Offer a short talk, demonstrate a project, or share a useful lesson from your work.',
            },
            {
                'title': 'Help the community grow',
                'description': 'Suggest a topic, welcome new people, or help make a future activity happen.',
            },
        ],
        'callout_heading': 'Start by finding an event that interests you.',
        'action_label': 'Explore events',
        'action_route': 'events',
    },
}


def home(request):
    return render(request, 'home.html')


def content_page(request, page_slug):
    return render(request, 'content_page.html', {'page': PAGE_CONTENT[page_slug]})
